"""Test the AI judge against PRs with known problems. Calls Claude Code, so it uses your plan or API key.

Usage: python evals/judge/run.py [--case NAME] [--repeat N]

Each case passes when every score falls in its expected range and every quoted line is in the diff.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def judge(name, case):
    folder = ROOT / "work" / "evals" / name
    folder.mkdir(parents=True, exist_ok=True)
    diff = "".join(f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n{hunk}"
                   for path, hunk in case["files"].items())
    (folder / "pr.json").write_text(json.dumps(case["pr"]), encoding="utf-8")
    (folder / "pr.diff").write_text(diff, encoding="utf-8")
    place = folder.relative_to(ROOT).as_posix()
    run = subprocess.run(
        [shutil.which("claude") or "claude", "-p", "--agent", "pr-diff-judge", "--tools", "Read,Grep,Glob"],
        input=f"Judge the PR described in {place}/pr.json, with the diff in {place}/pr.diff. There is no checkout.",
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=300)
    found = re.search(r"\{.*\}", run.stdout, re.S)
    if not found:
        raise ValueError(f"no JSON in the reply: {(run.stdout + run.stderr)[:300]}")
    return json.loads(found[0]), diff


def check(result, diff, expect):
    problems = [f"{key}={result.get(key)}, expected {low} to {high}"
                for key, (low, high) in expect.items() if not low <= result.get(key, 0) <= high]
    lines = {line.lstrip("+- ").rstrip() for line in diff.splitlines()}
    for finding in result["findings"]:
        if finding["line"].lstrip("+- ").rstrip() not in lines:
            problems.append(f"quotes a line that is not in the diff: {finding['line']!r}")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--repeat", type=int, default=1)
    args = ap.parse_args()
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    failed = 0
    for name, case in cases.items():
        if args.case in (None, name):
            for _ in range(args.repeat):
                try:
                    result, diff = judge(name, case)
                    problems = check(result, diff, case["expect"])
                    scores = {k: result.get(k) for k in ("scope", "duplication", "noise", "tests")}
                except (ValueError, KeyError, subprocess.TimeoutExpired) as error:
                    problems, scores = [repr(error)], {}
                failed += bool(problems)
                print("FAIL" if problems else "ok  ", name, scores, *problems, sep="  ", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
