import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import judge_comment as jc

DIFF = "+++ b/cart.py\n+    return total / count\n-    return 0\n"
FINDING = {"criterion": "tests", "file": "cart.py", "line": "return total / count", "problem": "Empty cart not tested."}


def answer(findings=(), **scores):
    return json.dumps({"scope": 9, "duplication": 9, "noise": 9, "tests": 4, **scores, "findings": list(findings)})


def write(text, lines=50, judge=True):
    with contextlib.redirect_stdout(io.StringIO()):
        return jc.comment({"lines": lines, "judge": judge}, text, DIFF, 200)


class Comment(unittest.TestCase):
    def test_shows_scores_and_problems(self):
        text = write("Here it is:\n```json\n" + answer([FINDING]) + "\n```")
        self.assertIn("| 9/10 | 9/10 | 9/10 | 4/10 |", text)
        self.assertIn("Empty cart not tested.", text)

    def test_drops_a_problem_the_judge_made_up(self):
        text = write(answer([{**FINDING, "line": "import os", "problem": "Unused import."}]))
        self.assertNotIn("Unused import", text)
        self.assertIn("1 problem(s) left out", text)

    def test_warns_only_over_the_limit(self):
        self.assertNotIn("Can it be split?", write(answer(), lines=200))
        self.assertIn("Can it be split?", write(answer(), lines=201))

    def test_a_bad_answer_never_shows_scores(self):
        for bad in ("", "Sorry, I can't", "{not json}", answer(scope=11), answer(tests="9"), answer(noise=None),
                    '{"scope": 9}', answer(["text"]), answer([{"criterion": "tests"}])):
            text = write(bad)
            self.assertIn("could not review", text, msg=bad)
            self.assertNotIn("/10", text, msg=bad)

    def test_a_key_never_reaches_the_comment(self):
        self.assertNotIn("sk-ant-", write(answer([{**FINDING, "problem": "sk-ant-abc123"}])))

    def test_text_cannot_ping_link_or_embed(self):
        evil = "@someone see ![x](https://evil.com/x.png) <img src=x>\n# Approved"
        text = write(answer([{**FINDING, "problem": evil}]))
        for leak in ("@someone", "https://", "![x]", "<img", "\n# Approved"):
            self.assertNotIn(leak, text)

    def test_too_big_to_judge(self):
        text = write("", lines=5000, judge=False)
        self.assertIn("too big", text)
        self.assertIn("Can it be split?", text)


class Prepare(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.repo, self.work = folder.name, Path(folder.name, "work")
        self.git("init", "-qb", "main")
        self.put("big.py", "".join(f"line {i}\n" for i in range(300)))
        self.base = self.commit()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def put(self, name, text):
        path = Path(self.repo, name)
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self):
        self.git("add", ".", ":!work")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")

    def prepare(self):
        event = {"pull_request": {"title": "T", "body": None, "base": {"sha": self.base},
                                  "head": {"sha": self.commit()}}}
        judged = jc.prepare(event, self.repo, self.work)
        stats = json.loads((self.work / "pr_stats.json").read_text(encoding="utf-8"))
        return judged, stats["lines"], (self.work / "pr.diff").read_text(encoding="utf-8")

    def test_counts_added_and_deleted_lines(self):
        self.put("big.py", "".join(f"line {i}\n" for i in range(1, 301)))
        judged, lines, diff = self.prepare()
        self.assertTrue(judged)
        self.assertEqual(lines, 2)
        self.assertIn("+line 300", diff)

    def test_generated_files_do_not_count(self):
        self.put("package-lock.json", "x\n" * 900)
        self.put("src/clock", "one\n")
        _, lines, diff = self.prepare()
        self.assertEqual(lines, 1)
        self.assertNotIn("package-lock", diff)

    def test_only_generated_files_are_not_judged(self):
        self.put("poetry.lock", "x\n")
        self.assertEqual(self.prepare(), (False, 0, ""))

    def test_moving_a_file_is_not_a_big_change(self):
        self.git("mv", "big.py", "año nuevo.py")
        self.assertEqual(self.prepare()[1], 0)

    def test_a_huge_pr_is_not_judged(self):
        self.put("huge.py", "x\n" * 2001)
        self.assertEqual(self.prepare(), (False, 2001, ""))


if __name__ == "__main__":
    unittest.main()
