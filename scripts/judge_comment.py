"""The part of the PR judge that needs no AI. Used by .github/workflows/judge.yml.

  judge_comment.py prepare EVENT.json   count the lines and save what the judge has to read
  judge_comment.py write                check the judge's answer and write the PR comment

"prepare" writes work/pr.json, work/pr.diff and work/pr_stats.json.
"write" reads the judge's answer from work/judge.txt and writes work/comment.md.
"""
import argparse
import json
import os
import re
from pathlib import Path

from events import ROOT, config
from survival import SKIP, git

CRITERIA = ("scope", "duplication", "noise", "tests")
TOO_BIG = 2000  # past this many lines nobody reviews well, and neither does the judge
MAX_FINDINGS = 10


# --- Before the judge

def changes(repo, base, head):
    """Return (lines changed, paths to review), leaving out generated files and moves without edits."""
    rows = iter(git(repo, "diff", "--numstat", "-z", "-M", f"{base}...{head}").split("\0"))
    lines, paths = 0, []
    for row in rows:
        if not row:
            continue
        plus, minus, path = row.split("\t", 2)
        names = [path] if path else [next(rows), next(rows)]  # a move lists the old and the new path
        if SKIP.search(names[-1]):
            continue
        paths += names
        if plus != "-":  # "-" means a binary file
            lines += int(plus) + int(minus)
    return lines, paths


def prepare(event, repo, work):
    pr = event["pull_request"]
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    lines, paths = changes(repo, base, head)
    judged = bool(paths) and lines <= TOO_BIG
    diff = git(repo, "diff", "-M", f"{base}...{head}", "--", *paths) if judged else ""
    work.mkdir(parents=True, exist_ok=True)
    (work / "pr.json").write_text(json.dumps({"title": pr["title"], "body": pr["body"] or ""}), encoding="utf-8")
    (work / "pr.diff").write_text(diff, encoding="utf-8")
    (work / "pr_stats.json").write_text(json.dumps({"lines": lines, "judge": judged}), encoding="utf-8")
    return judged


# --- After the judge

def plain(text):
    return text.strip().lstrip("+- ").rstrip()


def in_diff(quote, diff):
    """Is this exact line in the diff? Catches problems the judge made up."""
    return len(plain(quote)) > 2 and plain(quote) in {plain(line) for line in diff.splitlines()}


def parse(answer):
    """Return the judge's answer as (scores, findings), or raise ValueError if it is not valid."""
    found = re.search(r"\{.*\}", answer, re.S)
    if not found:
        raise ValueError("no JSON in the answer")
    result = json.loads(found[0])
    scores = {key: result.get(key) for key in CRITERIA}
    for key, value in scores.items():
        if type(value) is not int or not 1 <= value <= 10:
            raise ValueError(f"{key}={value!r}, expected 1 to 10")
    findings = result.get("findings")
    keys = ("criterion", "file", "line", "problem")
    if not isinstance(findings, list) or not all(
            isinstance(f, dict) and all(isinstance(f.get(k), str) for k in keys) for f in findings):
        raise ValueError("findings are not in the expected format")
    return scores, findings


def safe(text):
    """The judge has read a PR written by someone else, so its text must not ping people, link or embed."""
    text = " ".join(text.split())[:300]
    for old, new in (("&", "&amp;"), ("<", "&lt;"), ("@", "@​"), ("://", ":​//"), ("[", "\\["), ("`", "'")):
        text = text.replace(old, new)
    return text


def code(text):
    return "`" + " ".join(text.split())[:200].replace("`", "'") + "`"


def comment(stats, answer, diff, limit):
    out = ["### Pre-review", "", "An AI read this diff to save the reviewer time. **A person makes the decision.**", ""]
    if stats["lines"] > limit:
        out += [f"⚠️ **{stats['lines']} lines changed** (limit: {limit}). Can it be split?", ""]
    else:
        out += [f"{stats['lines']} lines changed (limit: {limit}).", ""]

    if not stats["judge"]:
        reason = "it is too big to judge well" if stats["lines"] > TOO_BIG else "there is nothing to judge in it"
        return "\n".join([*out, f"The AI did not read this PR: {reason}."]) + "\n"
    try:
        if "sk-ant-" in answer:
            raise ValueError("the answer contains something that looks like a key")
        scores, findings = parse(answer)
    except ValueError as error:
        print(f"judge's answer rejected: {error}")
        return "\n".join([*out, "The AI judge could not review this PR. It does not affect the merge."]) + "\n"

    real = [f for f in findings if f["criterion"] in CRITERIA and in_diff(f["line"], diff)]
    out += ["| Scope | Duplication | Noise | Tests |", "|---|---|---|---|",
            "| " + " | ".join(f"{scores[key]}/10" for key in CRITERIA) + " |", ""]
    if real:
        # Worst criterion first.
        real.sort(key=lambda f: scores[f["criterion"]])
        for f in real[:MAX_FINDINGS]:
            out.append(f"- **{f['criterion'].capitalize()}**, {code(f['file'])}: {safe(f['problem'])}  ")
            out.append(f"  {code(plain(f['line']))}")
        out += ["", f"Showing {MAX_FINDINGS} of {len(real)} problems."] if len(real) > MAX_FINDINGS else []
    else:
        out.append("No problems found.")
    if dropped := len(findings) - len(real):
        out += ["", f"_{dropped} problem(s) left out: the AI quoted code that is not in this PR._"]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare", "write"])
    ap.add_argument("event", nargs="?", help="GitHub's event file, for prepare")
    ap.add_argument("--repo", default=str(ROOT))
    args = ap.parse_args()
    work = ROOT / "work"
    if args.step == "prepare":
        event = json.loads(Path(args.event).read_text(encoding="utf-8"))
        judged = str(prepare(event, args.repo, work)).lower()
        print(f"judge={judged}")
        if "GITHUB_OUTPUT" in os.environ:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
                handle.write(f"judge={judged}\n")
        return
    answer = work / "judge.txt"
    text = comment(json.loads((work / "pr_stats.json").read_text(encoding="utf-8")),
                   answer.read_text(encoding="utf-8-sig", errors="replace") if answer.exists() else "",
                   (work / "pr.diff").read_text(encoding="utf-8"), config()["pr_line_limit"])
    (work / "comment.md").write_text(text, encoding="utf-8")
    print(work / "comment.md")


if __name__ == "__main__":
    main()
