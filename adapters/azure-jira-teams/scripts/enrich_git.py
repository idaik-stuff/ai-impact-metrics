"""Fill in PR size and first commit date from a local clone, instead of asking the model for them.

Usage: enrich_git.py --repo PATH --in work/delivery.jsonl --out work/delivery.enriched.jsonl

Each pull_request line needs "merge_commit". With squash merges the original commits are lost, so
first_commit_at is left out and lead time reads "no data" for that PR.
"""
import argparse
import json
from pathlib import Path

from survival import SKIP, git


def enrich(event, repo):
    if event["type"] != "pull_request":
        return event
    event = dict(event)
    commit = event.pop("merge_commit")
    added = deleted = files = 0
    for row in git(repo, "diff", "--numstat", "--no-renames", f"{commit}^1", commit).splitlines():
        plus, minus, path = row.split("\t")
        if plus != "-" and not SKIP.search(path):
            added, deleted, files = added + int(plus), deleted + int(minus), files + 1
    event.update(lines_added=added, lines_deleted=deleted, files=files)
    parents = git(repo, "rev-list", "--parents", "-1", commit).split()[1:]
    if len(parents) > 1:
        dates = git(repo, "log", "--format=%aI", commit, "--no-merges", f"^{parents[0]}").split()
        if dates:
            event["first_commit_at"] = min(dates)
    return event


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--in", dest="source", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    lines = Path(args.source).read_text(encoding="utf-8-sig").splitlines()
    events = [enrich(json.loads(line), args.repo) for line in lines if line.strip()]
    Path(args.out).write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    print(f"{len(events)} events -> {args.out}")


if __name__ == "__main__":
    main()
