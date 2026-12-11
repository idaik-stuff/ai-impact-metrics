"""Check that Claude copied the MCP data without changing it.

Usage: reconcile.py work/delivery.jsonl

With MCP, the data passes through the model on its way to the database, so it could mistype an id
or a date. Every id and timestamp must appear, character by character, in the raw answers that
hooks/guard_mcp.py saved in work/mcp/.
"""
import json
import re
import sys
from pathlib import Path

from events import ROOT


def unmatched(events, raw):
    problems = []
    for event in events:
        for key, value in event.items():
            if value is not None and (key in ("id", "merge_commit") or key.endswith("_at")):
                if not re.search(rf"(?<!\w){re.escape(str(value))}(?!\w)", raw):
                    problems.append(f"{event['type']} {event['id']}: {key}={value!r} is not in the source data")
    return problems


def main():
    raw = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "work" / "mcp").glob("*.json"))
    if not raw:
        sys.exit("work/mcp is empty: the hook did not save any answer, so nothing can be checked")
    lines = Path(sys.argv[1]).read_text(encoding="utf-8-sig").splitlines()
    problems = unmatched([json.loads(line) for line in lines if line.strip()], raw)
    if problems:
        sys.exit("\n".join(problems))
    print("all ids and dates match the source data")


if __name__ == "__main__":
    main()
