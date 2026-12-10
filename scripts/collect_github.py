"""Read pull requests, deployments and incidents from GitHub with the gh CLI, as JSONL. Read-only.

Usage: collect_github.py --repo owner/name --since 2026-10-26 --out work/github.jsonl
                         [--deployments merges|releases]

With "merges", every merge to the default branch counts as a deployment, which only makes sense
under continuous deployment. Incidents are issues with the "incident" label.
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from events import when

QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { name }
    pullRequests(first: 25, after: $cursor, states: MERGED,
                 orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title headRefName baseRefName createdAt mergedAt updatedAt
        additions deletions changedFiles
        author { login __typename }
        labels(first: 20) { nodes { name } }
        commits(first: 100) { nodes { commit { committedDate } } }
        reviews(first: 50) { nodes { submittedAt state author { login __typename } } }
      }
    }
  }
}"""


def gh(*args):
    run = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if run.returncode:
        sys.exit(f"gh failed: {run.stderr.strip()}")
    return json.loads(run.stdout)


def pull_request(node):
    author = (node["author"] or {}).get("login", "ghost")
    reviews = [r for r in node["reviews"]["nodes"] if r["author"] and r["submittedAt"]
               and r["author"]["__typename"] == "User" and r["author"]["login"] != author]
    commits = [c["commit"]["committedDate"] for c in node["commits"]["nodes"]]
    labels = {label["name"].lower() for label in node["labels"]["nodes"]}
    opened = when(node["createdAt"])
    return {
        "type": "pull_request", "id": str(node["number"]), "author": author,
        "created_at": node["createdAt"], "merged_at": node["mergedAt"],
        "first_commit_at": min(commits, default=None),
        "first_review_at": min((r["submittedAt"] for r in reviews), default=None),
        "approved_at": max((r["submittedAt"] for r in reviews if r["state"] == "APPROVED"), default=None),
        "lines_added": node["additions"], "lines_deleted": node["deletions"],
        "files": node["changedFiles"],
        "commits_after_open": sum(when(c) > opened for c in commits),
        "reviewers": sorted({r["author"]["login"] for r in reviews}),
        "is_revert": node["title"].lower().startswith("revert"),
        "is_hotfix": "hotfix" in labels or bool(re.match(r"hotfix[/-]", node["headRefName"])),
    }


def merged_prs(repo, since):
    """Yield (node, default branch), newest first, until PRs are older than since."""
    owner, name = repo.split("/")
    cursor = None
    while True:
        page = [f"cursor={cursor}"] if cursor else []
        fields = [f"query={QUERY}", f"owner={owner}", f"name={name}", *page]
        data = gh("api", "graphql", *(x for f in fields for x in ("-f", f)))["data"]["repository"]
        for node in data["pullRequests"]["nodes"]:
            if when(node["updatedAt"]) < since:
                return
            if when(node["mergedAt"]) >= since and node["baseRefName"] == data["defaultBranchRef"]["name"]:
                yield node
        if not data["pullRequests"]["pageInfo"]["hasNextPage"]:
            return
        cursor = data["pullRequests"]["pageInfo"]["endCursor"]


def collect(repo, since_text, deployments):
    since = when(since_text)
    for node in merged_prs(repo, since):
        event = pull_request(node)
        if (node["author"] or {}).get("__typename") != "Bot":
            yield event
        if deployments == "merges":
            yield {"type": "deployment", "id": f"pr-{node['number']}",
                   "deployed_at": node["mergedAt"], "is_hotfix": event["is_hotfix"]}
    if deployments == "releases":
        for page in gh("api", "--paginate", "--slurp", f"repos/{repo}/releases"):
            for rel in page:
                if rel["published_at"] and when(rel["published_at"]) >= since:
                    yield {"type": "deployment", "id": rel["tag_name"], "deployed_at": rel["published_at"],
                           "is_hotfix": "hotfix" in (rel["name"] or "").lower()}
    issues = f"repos/{repo}/issues?labels=incident&state=all&since={since.date()}T00:00:00Z"
    for page in gh("api", "--paginate", "--slurp", issues):
        for issue in page:
            if "pull_request" not in issue:
                yield {"type": "incident", "id": str(issue["number"]), "opened_at": issue["created_at"],
                       "resolved_at": issue["closed_at"], "summary": issue["title"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--since", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--deployments", choices=["merges", "releases"], default="merges")
    args = ap.parse_args()
    events = list(collect(args.repo, args.since, args.deployments))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events),
                              encoding="utf-8")
    print(dict(Counter(e["type"] for e in events)))


if __name__ == "__main__":
    main()
