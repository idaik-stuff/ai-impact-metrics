"""Turn a draft with placeholders into the final report.

The draft may not contain a single digit: every number is a {{metric}} placeholder, filled from
work/metrics.json. That is how "no model produced a number" is enforced instead of promised.

Placeholders: {{lead_time}}, {{lead_time.baseline}}, {{lead_time.n}}, {{lead_time.direction}}
"""
import argparse
import json
import re
import sys
from collections import Counter

import glossary
from events import ROOT, config

PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)(?:\.(baseline|n|direction))?\s*\}\}")
LAYERS = {
    "flow": ("Flow", "Do we deliver faster?"),
    "quality": ("Quality", "Is what we deliver well made?"),
    "experience": ("Experience", "How is the team doing?"),
}


def show(value, unit):
    if value is None:
        return "no data"
    text = f"{value:.1f}".removesuffix(".0")
    return text + ("%" if unit == "%" else f" {unit}" if unit else "")


def render(draft, result):
    problems = []
    outside = PLACEHOLDER.sub("", draft)
    problems += [f"number typed by hand: {line.strip()!r}"
                 for line in outside.splitlines() if re.search(r"\d", line)]
    problems += [f"malformed placeholder: {p}" for p in re.findall(r"\{\{[^}]*\}\}", outside)]
    if "dev-" in outside.lower():
        problems.append("may mention an individual developer ('dev-')")

    def fill(match):
        key, part = match.groups()
        metric = result["metrics"].get(key)
        if metric is None:
            problems.append(f"unknown metric: {match[0]}")
            return match[0]
        if part in ("n", "direction"):
            return str(metric[part])
        value = metric[part or "value"]
        if value is None:
            problems.append(f"no data for: {match[0]}")
        return show(value, metric["unit"])

    body = PLACEHOLDER.sub(fill, draft)
    if problems:
        raise ValueError("\n".join(problems))

    lines = [f"# AI impact, week {result['week_start']} to {result['week_end']}", ""]
    if result["profile"] == "demo":
        lines += ["> Demo: the team and all the data are fictional.", ""]
    lines += ["## The three layers", "", "| Layer | Question | Result | Its metrics |", "|---|---|---|---|"]
    for layer, (name, question) in LAYERS.items():
        votes = Counter(m["direction"] for m in result["metrics"].values() if m["layer"] == layer)
        tally = ", ".join(f"{votes[d]} {d}" for d in ("better", "flat", "worse") if votes[d])
        lines.append(f"| {name} | {question} | **{result['layers'][layer]}** | {tally or 'none'} |")
    agree = "The three layers agree." if result["layers_agree"] else (
        "The three layers do not agree, so this is only a hypothesis.")
    lines += ["", agree, "", body.strip(), "", "## Numbers", "",
              f"Baseline: the previous {result['baseline_weeks']} weeks. Sample size in brackets."]
    sections = [*((layer, name) for layer, (name, _) in LAYERS.items()), (None, "Context (doesn't count)")]
    for layer, name in sections:
        lines += ["", f"### {name}", "", "| Metric | This week | Baseline | Trend |", "|---|---|---|---|"]
        for m in result["metrics"].values():
            if m["layer"] == layer:
                lines.append(f"| {m['label']} | {show(m['value'], m['unit'])} ({m['n']}) | "
                             f"{show(m['baseline'], m['unit'])} ({m['baseline_n']}) | {m['direction']} |")
    lines.append("")
    lines += [f"- Caveat: {w}." for w in result["warnings"]]
    cfg = config()
    lines += ["", "## How to read this", "",
              f"- **flat**: changed by {cfg['direction_tolerance']:.0%} or less, too little to mean anything.",
              "- **better** or **worse**: changed by more than that.",
              f"- **insufficient data**: fewer than {cfg['min_sample']} cases to compare or, for failures, "
              f"fewer than {cfg['min_failures']}.",
              "- **not scored**: shown for context, because going up is neither good nor bad by itself.",
              "- **A layer's result**: whether more of its metrics got better or worse. Flat ones don't count."]
    lines += glossary.render(result["metrics"], sections, cfg)
    return "\n".join(lines).rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    args = ap.parse_args()
    result = json.loads((ROOT / "work" / "metrics.json").read_text(encoding="utf-8"))
    with open(args.draft, encoding="utf-8-sig") as handle:
        draft = handle.read()
    try:
        report = render(draft, result)
    except ValueError as error:
        sys.exit(f"report rejected:\n{error}")
    out = ROOT / "reports" / f"{result['profile']}-{result['week_start']}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
