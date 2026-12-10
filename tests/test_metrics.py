import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import compute
import demo
import glossary
import render
import survival
from events import CONTRACT, Store, config, redact, validate, when

CFG = {**config(), "sources": ["pull_request", "deployment", "incident", "pulse"]}


def data(**given):
    return {kind: given.get(kind, []) for kind in CONTRACT}


def pr(number, day, **extra):
    return {"id": str(number), "author": "a", "created_at": f"2026-11-{day}T10:00:00Z",
            "first_commit_at": f"2026-11-{day}T08:00:00Z", "merged_at": f"2026-11-{day}T14:00:00Z",
            "lines_added": 10, "lines_deleted": 0, "files": 1, **extra}


class Privacy(unittest.TestCase):
    def test_redacts(self):
        text = redact("Ask Rowan (@rowan, rowan@x.com, +34 600 123 456) https://x.com/a", ["Rowan"])
        for leak in ("Rowan", "@rowan", "x.com", "600"):
            self.assertNotIn(leak, text)

    def test_keeps_ordinary_numbers(self):
        text = "Waited 3 days, 250 lines, on 2026-11-23 at 10:30"
        self.assertEqual(redact(text), text)

    def test_pulse_cannot_carry_an_author(self):
        with self.assertRaises(ValueError):
            validate({"type": "pulse", "id": "1", "submitted_at": "2026-11-23", "satisfaction": 3,
                      "focus": 3, "author": "x"})

    def test_nothing_identifiable_reaches_the_database(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store("demo", folder)
            store.save(demo.dataset()[0])
            raw = "".join(r[0] for r in store.db.execute("SELECT payload FROM events"))
            store.close()
        for leak in ("birch@example.com", "@maple", '"maple"', '"cedar"'):
            self.assertNotIn(leak, raw)

    def test_a_bad_batch_stores_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store("demo", folder)
            with self.assertRaises(ValueError):
                store.save([{"type": "deployment", "id": "1", "deployed_at": "2026-11-23"}, {"type": "nope"}])
            self.assertEqual(store.load("deployment"), [])
            store.close()


class Metrics(unittest.TestCase):
    def result(self, cfg=CFG, **given):
        return compute.build(data(**given), date(2026, 11, 25), cfg)

    def test_lead_time_runs_from_commit_to_production(self):
        m = self.result(pull_request=[pr(1, 24)],
                        deployment=[{"id": "d", "deployed_at": "2026-11-24T20:00:00Z"}])["metrics"]
        self.assertEqual(m["lead_time"]["value"], 12)
        self.assertEqual(m["deploy_time"]["value"], 6)

    def test_a_hotfix_excludes_the_pr_from_clean_lead_time(self):
        m = self.result(pull_request=[pr(1, 24)],
                        deployment=[{"id": "d", "deployed_at": "2026-11-24T20:00:00Z"},
                                    {"id": "h", "deployed_at": "2026-11-25T08:00:00Z", "is_hotfix": True}])["metrics"]
        self.assertIsNone(m["clean_lead_time"]["value"])

    def test_change_failure_rate(self):
        deploys = [{"id": f"d{i}", "deployed_at": f"2026-11-2{i}T08:00:00Z"} for i in range(4, 8)]
        m = self.result(deployment=deploys,
                        incident=[{"id": "i", "opened_at": "2026-11-24T09:00:00Z", "summary": "x"}],
                        incident_link=[{"id": "i", "verdict": "caused", "deployment_id": "d4"}])["metrics"]
        self.assertEqual(m["change_failure_rate"]["value"], 25)

    def test_an_unclassified_incident_blocks_the_failure_rate(self):
        r = self.result(deployment=[{"id": "d", "deployed_at": "2026-11-24"}],
                        incident=[{"id": "i", "opened_at": "2026-11-24T09:00:00Z", "summary": "x"}])
        self.assertIsNone(r["metrics"]["change_failure_rate"]["value"])
        self.assertTrue(any("not classified" in w for w in r["warnings"]))

    def test_a_missing_source_is_no_data_and_not_zero(self):
        cfg = {**CFG, "sources": ["pull_request", "deployment"]}
        m = self.result(cfg, deployment=[{"id": "d", "deployed_at": "2026-11-24"}])["metrics"]
        self.assertIsNone(m["change_failure_rate"]["value"])

    def test_a_small_pulse_group_is_hidden(self):
        pulses = [{"id": str(i), "submitted_at": "2026-11-24", "satisfaction": 1, "focus": 1} for i in range(3)]
        self.assertIsNone(self.result(pulse=pulses)["metrics"]["satisfaction"]["value"])

    def test_pr_count_never_votes(self):
        m = self.result(pull_request=[pr(i, 24) for i in range(50)])["metrics"]
        self.assertEqual(m["merged_prs"]["direction"], "not scored")

    def test_direction(self):
        def go(key, now, base):
            return compute.direction(key, (now, 9), (base, 9), CFG)
        self.assertEqual(go("lead_time", 5, 10), "better")
        self.assertEqual(go("code_survival", 50, 90), "worse")
        self.assertEqual(go("focus", 4.1, 4), "flat")
        self.assertEqual(go("pickup_time", 10, 0), "worse")
        self.assertEqual(compute.direction("lead_time", (1, 2), (9, 9), CFG), "insufficient data")


    def test_one_failure_is_not_a_trend(self):
        def go(now, base):
            return compute.direction("change_failure_rate", now, base, CFG)
        self.assertEqual(go((20, 5), (5, 20)), "insufficient data")  # 1 of 5, before 1 of 20
        self.assertEqual(go((40, 5), (5, 20)), "worse")              # 2 of 5
        self.assertEqual(go((0, 5), (5, 20)), "insufficient data")   # before, only 1 of 20
        self.assertEqual(go((0, 5), (25, 20)), "better")             # before, 5 of 20

    def test_a_hotfix_is_not_a_planned_deployment(self):
        m = self.result(deployment=[{"id": "d", "deployed_at": "2026-11-24"},
                                    {"id": "h", "deployed_at": "2026-11-25", "is_hotfix": True}])["metrics"]
        self.assertEqual(m["deploy_frequency"]["value"], 1)

    def test_a_failure_and_its_hotfix_vote_once(self):
        deploys = [{"id": "d", "deployed_at": "2026-11-24"},
                   {"id": "h", "deployed_at": "2026-11-25", "is_hotfix": True}]
        self.assertIsNone(self.result(deployment=deploys)["metrics"]["rework_rate"]["layer"])
        cfg = {**CFG, "sources": ["deployment"]}
        self.assertEqual(self.result(cfg, deployment=deploys)["metrics"]["rework_rate"]["layer"], "quality")


class Report(unittest.TestCase):
    def setUp(self):
        self.result = {"profile": "demo",
                       **compute.build(data(pull_request=[pr(1, 24)]), date(2026, 11, 25), CFG)}

    def test_fills_placeholders(self):
        self.assertIn("is 10 lines", render.render("Size is {{pr_size}} lines", self.result))

    def test_shows_the_three_layers(self):
        report = render.render("Fine", self.result)
        for name in ("Flow", "Quality", "Experience"):
            self.assertIn(f"### {name}", report)
        for metric in self.result["metrics"].values():
            self.assertIn(metric["label"], report)

    def test_every_metric_is_in_the_glossary(self):
        self.assertEqual(set(glossary.METRICS), set(compute.CATALOGUE))

    def test_rejects(self):
        for bad in ("PRs doubled to 20", "{{made_up}}", "{{satisfaction}}", "{{PR Size}}", "see dev-abcdefab"):
            with self.assertRaises(ValueError, msg=bad):
                render.render(bad, self.result)


class Survival(unittest.TestCase):
    def test_counts_lines_rewritten_within_two_weeks(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as repo:
            def commit(name, text, day):
                Path(repo, name).write_text(text)
                env = {**os.environ, "GIT_AUTHOR_DATE": day, "GIT_COMMITTER_DATE": day}
                subprocess.run(["git", "-C", repo, "add", "."], check=True, capture_output=True)
                subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                                "-qm", "x"], check=True, env=env)
            subprocess.run(["git", "init", "-qb", "main", repo], check=True)
            commit("b.py", "start\n", "2026-10-01T10:00:00Z")
            commit("a.py", "one\ntwo\nthree\nfour\n", "2026-11-05T10:00:00Z")
            commit("a.py", "one\nTWO\nthree\nfour\n", "2026-11-17T10:00:00Z")  # inside two weeks: rework
            commit("a.py", "one\nTWO\nTHREE\nFOUR\n", "2026-11-28T10:00:00Z")  # later: does not count
            self.assertEqual(survival.measure(repo, "main", when("2026-11-30")), (4, 3))


if __name__ == "__main__":
    unittest.main()
