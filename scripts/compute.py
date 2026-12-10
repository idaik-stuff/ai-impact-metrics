"""Compute DORA, SPACE and PR quality metrics for one week. No model is involved.

Usage: compute.py --profile demo --week 2026-11-23   (any date in the week to report)
Writes work/metrics.json.
"""
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from statistics import mean, median

from events import CONTRACT, ROOT, Store, config, when

# key: (label, unit, which direction is better, layer it votes in)
CATALOGUE = {
    "lead_time": ("Lead time for changes (median)", "h", "down", "flow"),
    "deploy_frequency": ("Planned deployments per week", "", "up", "flow"),
    "coding_time": ("Coding time (median)", "h", None, None),
    "pickup_time": ("Wait for first review (median)", "h", "down", "flow"),
    "review_time": ("Review time (median)", "h", "down", "flow"),
    "deploy_time": ("Merge to production (median)", "h", None, None),
    "idle_prs": ("PRs that waited too long for review", "%", "down", "flow"),
    "reviewer_concentration": ("Reviews done by the two busiest reviewers", "%", None, None),
    "change_failure_rate": ("Change failure rate", "%", "down", "quality"),
    "restore_time": ("Time to restore service (median)", "h", "down", "quality"),
    "rework_rate": ("Rework rate (hotfix deployments)", "%", "down", "quality"),
    "pr_size": ("PR size, lines (median)", "", None, None),
    "oversized_prs": ("PRs over the line limit", "%", "down", "quality"),
    "iterations": ("Commits after the PR opens (median)", "", "down", "quality"),
    "revert_rate": ("Reverted PRs", "%", "down", "quality"),
    "clean_lead_time": ("Lead time without rework (median)", "h", "down", "quality"),
    "code_survival": ("14-day code survival", "%", "up", "quality"),
    "judge_score": ("Diff cleanliness, AI judge (median, of 10)", "", None, None),
    "satisfaction": ("Satisfaction (pulse, of 5)", "", "up", "experience"),
    "focus": ("Focus time (pulse, of 5)", "", "up", "experience"),
    "negative_comments": ("Negative pulse comments", "%", "down", "experience"),
    # Activity is reported but never votes: with AI it is too easy to inflate.
    "merged_prs": ("Merged PRs per developer per week (activity only)", "", None, None),
}


# Rates of rare events: one single failure is not a trend.
RARE = {"change_failure_rate", "rework_rate", "revert_rate"}


def hours(start, end):
    if not start or not end:
        return None
    return max(0.0, (when(end) - when(start)).total_seconds() / 3600)


def med(values):
    values = [v for v in values if v is not None]
    return (median(values), len(values)) if values else (None, 0)


def share(hits, total):
    return (100 * hits / total, total) if total else (None, 0)


def window(data, start, end, cfg, warnings):
    """Return {key: (value, sample size)} for start <= time < end."""
    def inside(text):
        return bool(text) and start <= when(text) < end

    has = set(cfg["sources"])  # a source we don't have means "no data", never zero
    weeks = (end - start).days / 7
    out = {key: (None, 0) for key in CATALOGUE}
    prs = [p for p in data["pull_request"] if inside(p.get("merged_at"))]
    all_deploys = sorted(data["deployment"], key=lambda d: when(d["deployed_at"]))
    deploys = [d for d in all_deploys if inside(d["deployed_at"])]

    def deployed(pr):
        merged = when(pr["merged_at"])
        return next((d["deployed_at"] for d in all_deploys if when(d["deployed_at"]) >= merged), None)

    if "pull_request" in has:
        out["merged_prs"] = (len(prs) / cfg["team_size"] / weeks, len(prs))
        out["coding_time"] = med([hours(p.get("first_commit_at"), p["created_at"]) for p in prs])
        waits = [hours(p["created_at"], p["first_review_at"]) for p in prs if p.get("first_review_at")]
        out["pickup_time"] = med(waits)
        out["idle_prs"] = share(sum(w > cfg["idle_pr_hours"] for w in waits), len(waits))
        out["review_time"] = med([hours(p.get("first_review_at"), p.get("approved_at") or p["merged_at"])
                                  for p in prs])
        counts = Counter(r for p in prs for r in p.get("reviewers", []))
        if len(counts) >= 3:
            out["reviewer_concentration"] = share(sum(n for _, n in counts.most_common(2)),
                                                  sum(counts.values()))
        sizes = [p["lines_added"] + p["lines_deleted"] for p in prs]
        out["pr_size"] = med(sizes)
        out["oversized_prs"] = share(sum(s > cfg["pr_line_limit"] for s in sizes), len(sizes))
        out["iterations"] = med([p.get("commits_after_open") for p in prs])
        out["revert_rate"] = share(sum(bool(p.get("is_revert")) for p in prs), len(prs))

    if "deployment" in has:
        planned = [d for d in deploys if not d.get("is_hotfix")]  # an urgent fix is not progress
        out["deploy_frequency"] = (len(planned) / weeks, len(planned))
        out["rework_rate"] = share(sum(bool(d.get("is_hotfix")) for d in deploys), len(deploys))

    if {"pull_request", "deployment"} <= has:
        out["deploy_time"] = med([hours(p["merged_at"], deployed(p)) for p in prs])
        out["lead_time"] = med([hours(p.get("first_commit_at"), deployed(p)) for p in prs])
        hotfixes = [when(d["deployed_at"]) for d in all_deploys if d.get("is_hotfix")]
        horizon = timedelta(hours=cfg["hotfix_window_hours"])
        clean = []
        for p in prs:
            live = deployed(p)
            if live and not any(timedelta(0) < h - when(live) <= horizon for h in hotfixes):
                clean.append(hours(p["created_at"], live))
        out["clean_lead_time"] = med(clean)

    if "incident" in has:
        links = {e["id"]: e for e in data["incident_link"]}
        opened = [i for i in data["incident"] if inside(i["opened_at"])]
        missing = sum(i["id"] not in links for i in opened)
        unclear = sum(i["id"] in links and links[i["id"]]["verdict"] == "unclear" for i in opened)
        if missing:
            warnings.append(f"{missing} incident(s) not classified yet, so change failure rate is not reported")
        elif "deployment" in has:
            bad = {e.get("deployment_id") for e in links.values() if e["verdict"] == "caused"}
            out["change_failure_rate"] = share(sum(d["id"] in bad for d in deploys), len(deploys))
        if unclear:
            warnings.append(f"{unclear} incident(s) with an unclear cause, not counted as failures")
        out["restore_time"] = med([hours(i["opened_at"], i["resolved_at"])
                                   for i in data["incident"] if inside(i.get("resolved_at"))])

    if "pulse" in has:
        pulses = [p for p in data["pulse"] if inside(p["submitted_at"])]
        if len(pulses) >= cfg["min_pulse_responses"]:
            out["satisfaction"] = (mean(p["satisfaction"] for p in pulses), len(pulses))
            out["focus"] = (mean(p["focus"] for p in pulses), len(pulses))
            ids = {p["id"] for p in pulses}
            labels = [e["sentiment"] for e in data["pulse_label"] if e["id"] in ids]
            out["negative_comments"] = share(labels.count("negative"), len(labels))
        else:
            warnings.append("too few pulse responses to report without identifying people")

    out["judge_score"] = med([mean(e[k] for k in ("scope", "duplication", "noise", "tests"))
                              for e in data["judge"] if inside(e["judged_at"])])
    runs = sorted((e for e in data["survival"] if inside(e["as_of"])), key=lambda e: when(e["as_of"]))
    if runs:
        out["code_survival"] = share(runs[-1]["survived"], runs[-1]["added"])
    return out


def direction(key, now, before, cfg):
    better = CATALOGUE[key][2]
    (value, n), (base, base_n) = now, before
    if better is None:
        return "not scored"
    if value is None or base is None or min(n, base_n) < cfg["min_sample"]:
        return "insufficient data"
    change = (value - base) / abs(base) if base else (value > 0) - (value < 0)
    if abs(change) <= cfg["direction_tolerance"]:
        return "flat"
    verdict = "better" if (change > 0) == (better == "up") else "worse"
    if key in RARE:
        # Getting worse needs several failures now, getting better needs several before.
        rate, total = now if verdict == "worse" else before
        if round(rate * total / 100) < cfg["min_failures"]:
            return "insufficient data"
    return verdict


def layer_verdict(directions):
    votes = [d for d in directions if d in ("better", "worse", "flat")]
    if not votes:
        return "insufficient data"
    score = votes.count("better") - votes.count("worse")
    return "better" if score > 0 else "worse" if score < 0 else "flat"


def build(data, day, cfg):
    start = datetime.combine(day - timedelta(days=day.weekday()), datetime.min.time(), timezone.utc)
    end = start + timedelta(days=7)
    warnings = []
    now = window(data, start, end, cfg, warnings)
    before = window(data, start - timedelta(weeks=cfg["baseline_weeks"]), start, cfg, [])
    metrics = {}
    for key, (label, unit, _, layer) in CATALOGUE.items():
        metrics[key] = {"label": label, "unit": unit, "layer": layer,
                        "value": now[key][0], "n": now[key][1],
                        "baseline": before[key][0], "baseline_n": before[key][1],
                        "direction": direction(key, now[key], before[key], cfg)}
    # A failed deployment and its hotfix are the same problem, so they never vote twice.
    if metrics["change_failure_rate"]["value"] is not None:
        metrics["rework_rate"]["layer"] = None
    layers = {name: layer_verdict([m["direction"] for m in metrics.values() if m["layer"] == name])
              for name in ("flow", "quality", "experience")}
    seen = set(layers.values())
    return {"week_start": start.date().isoformat(),
            "week_end": (end - timedelta(days=1)).date().isoformat(),
            "baseline_weeks": cfg["baseline_weeks"], "metrics": metrics, "layers": layers,
            "layers_agree": len(seen) == 1 and seen != {"insufficient data"}, "warnings": warnings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["demo", "live"], required=True)
    ap.add_argument("--week", required=True, help="any date in the week, YYYY-MM-DD")
    args = ap.parse_args()
    store = Store(args.profile)
    data = {kind: store.load(kind) for kind in CONTRACT}
    result = {"profile": args.profile,
              **build(data, datetime.fromisoformat(args.week).date(), config())}
    out = ROOT / "work" / "metrics.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"layers: {result['layers']}  agree: {result['layers_agree']}")
    for warning in result["warnings"]:
        print("warning:", warning)


if __name__ == "__main__":
    main()
