"""14-day code survival, as JSONL, ready for ingest.py.

Share of the lines merged between 28 and 14 days before --as-of that were still there,
unmodified, 14 days after they were merged. Only reads the repository.

Usage: survival.py --repo PATH --branch main --as-of 2026-11-29 --out work/survival.jsonl
"""
import argparse
import json
import re
import subprocess
from datetime import timedelta
from pathlib import Path

from events import when

SKIP = re.compile(r"(^|/)(node_modules|dist|build|vendor)/|[.-]lock(\.json|\.yaml)?$|\.(min\.js|map|svg|snap)$")


def git(repo, *args, check=True):
    run = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=off", *args], capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    if check and run.returncode:
        raise RuntimeError(run.stderr.strip())
    return "" if run.returncode else run.stdout


def blamed(repo, snapshot, path, commits):
    """Lines of path at snapshot that were last written by one of these commits."""
    text = git(repo, "blame", "-w", "--line-porcelain", snapshot, "--", path, check=False)
    return sum(line[:40] in commits for line in text.split("\n")
               if re.match(r"[0-9a-f]{40} \d+ \d+", line))


def measure(repo, branch, as_of):
    added = survived = 0
    log = git(repo, "log", "--first-parent", "--format=%H %cI", branch,
              f"--since={(as_of - timedelta(days=28)).isoformat()}",
              f"--until={(as_of - timedelta(days=14)).isoformat()}")
    for line in log.splitlines():
        commit, stamp = line.split()
        if not git(repo, "rev-parse", "--verify", "-q", commit + "^1", check=False):
            continue  # the first commit of the repository has nothing to compare with
        later = git(repo, "rev-list", "-1", "--first-parent",
                    f"--until={(when(stamp) + timedelta(days=14)).isoformat()}", branch).strip()
        own = set(git(repo, "rev-list", commit, f"^{commit}^1").split())
        moved = {}
        for row in git(repo, "diff", "--name-status", "-M", "--diff-filter=R", commit, later).splitlines():
            _, old, new = row.split("\t")
            moved[old] = new
        for row in git(repo, "diff", "--numstat", "--no-renames", f"{commit}^1", commit).splitlines():
            plus, _, path = row.split("\t")
            if plus in ("-", "0") or SKIP.search(path):
                continue
            added += blamed(repo, commit, path, own)
            survived += blamed(repo, later, moved.get(path, path), own)
    return added, survived


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--branch", default="main")
    ap.add_argument("--as-of", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    as_of = when(args.as_of)
    added, survived = measure(args.repo, args.branch, as_of)
    event = {"type": "survival", "id": as_of.date().isoformat(), "as_of": as_of.isoformat(),
             "added": added, "survived": survived}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(event) + "\n", encoding="utf-8")
    print(event)


if __name__ == "__main__":
    main()
