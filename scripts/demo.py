"""Load the fictional dataset. --labels also loads ready-made classifications, to run with no AI at all."""
import argparse
import random
from datetime import datetime, timedelta, timezone

from events import ROOT, Store

FIRST = datetime(2026, 10, 26, 8, tzinfo=timezone.utc)  # five weeks; the last one starts 2026-11-23
TEAM = ["maple", "cedar", "birch", "willow", "rowan"]
SENIORS = TEAM[:2]
COMMENTS = [  # (comment, sentiment, theme). The personal data is fake, to show it being redacted.
    ("I spend half the day waiting for a review, ping me at birch@example.com", "negative", "reviews"),
    ("Two people review everything, @maple looks exhausted", "negative", "reviews"),
    ("Hard to find a quiet hour, too many interruptions", "negative", "focus"),
    ("The new specs make it much clearer what to build", "positive", "tooling"),
    ("Normal week", "neutral", "other"),
]
INCIDENTS = [  # (days from start, hours open, summary, verdict)
    (9, 3, "Login returns an error right after the release", "caused"),
    (23, 2, "Email provider outage, their status page confirms it", "not_caused"),
    (31, 5, "Export button fails since today's deployment", "caused"),
    (32, 2, "Reports page slow for some users, no cause found", "unclear"),
]


def dataset(seed=7):
    rng = random.Random(seed)
    events, labels, number = [], [], 100
    for week in range(5):
        start = FIRST + timedelta(weeks=week)
        last = week == 4  # the story: in the last week PRs grow and reviews become the bottleneck
        for _ in range(14 if last else 11):
            number += 1
            commit = start + timedelta(hours=rng.uniform(0, 48))
            opened = commit + timedelta(hours=rng.uniform(1, 4) if last else rng.uniform(4, 14))
            review = opened + timedelta(hours=rng.uniform(36, 62) if last else rng.uniform(4, 24))
            approved = review + timedelta(hours=rng.uniform(2, 16))
            author = rng.choice(TEAM)
            pool = [p for p in (SENIORS if rng.random() < .85 else TEAM[2:]) if p != author]
            events.append({
                "type": "pull_request", "id": str(number), "author": author,
                "first_commit_at": commit.isoformat(), "created_at": opened.isoformat(),
                "first_review_at": review.isoformat(), "approved_at": approved.isoformat(),
                "merged_at": (approved + timedelta(hours=1)).isoformat(),
                "lines_added": rng.randint(120, 620) if last else rng.randint(20, 240),
                "lines_deleted": rng.randint(0, 40), "files": rng.randint(1, 14),
                "commits_after_open": rng.randint(2, 6) if last else rng.randint(0, 3),
                "reviewers": [rng.choice(pool)], "is_revert": last and number % 7 == 0, "is_hotfix": False})
        for day in range(1, 6):
            events.append({"type": "deployment", "id": f"w{week}d{day}", "is_hotfix": last and day == 5,
                           "deployed_at": (start + timedelta(days=day, hours=1)).isoformat()})
        for i, (comment, sentiment, theme) in enumerate(COMMENTS):
            events.append({"type": "pulse", "id": f"w{week}p{i}", "comment": comment,
                           "satisfaction": rng.randint(2, 3) if last else rng.randint(3, 5),
                           "focus": rng.randint(1, 3) if last else rng.randint(3, 5),
                           "submitted_at": (start + timedelta(days=4)).isoformat()})
            labels.append({"type": "pulse_label", "id": f"w{week}p{i}", "sentiment": sentiment, "theme": theme})
    for i, (days, length, summary, verdict) in enumerate(INCIDENTS, 1):
        opened = FIRST + timedelta(days=days, hours=3)
        events.append({"type": "incident", "id": f"INC-{i}", "opened_at": opened.isoformat(),
                       "resolved_at": (opened + timedelta(hours=length)).isoformat(), "summary": summary})
        label = {"type": "incident_link", "id": f"INC-{i}", "verdict": verdict, "evidence": summary}
        if verdict == "caused":
            label["deployment_id"] = f"w{days // 7}d{days % 7}"
        labels.append(label)
    for days, added, survived in ((20, 1800, 1590), (34, 2100, 1510)):
        stamp = FIRST + timedelta(days=days)
        events.append({"type": "survival", "id": stamp.date().isoformat(), "as_of": stamp.isoformat(),
                       "added": added, "survived": survived})
    return events, labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", action="store_true")
    args = ap.parse_args()
    (ROOT / "data" / "demo.sqlite").unlink(missing_ok=True)
    events, labels = dataset()
    print(f"loaded {Store('demo').save(events + (labels if args.labels else []))} fictional events")


if __name__ == "__main__":
    main()
