"""Validate, redact and store events. Usage: ingest.py --profile live FILE.jsonl (or - for stdin)"""
import argparse
import json
import sys

from events import Store


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--profile", choices=["demo", "live"], required=True)
    args = ap.parse_args()
    if args.file == "-":
        text = sys.stdin.buffer.read().decode("utf-8-sig")
    else:
        with open(args.file, encoding="utf-8-sig") as handle:
            text = handle.read()
    events = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as error:
                sys.exit(f"line {number}: not valid JSON ({error}). Nothing was stored.")
    try:
        print(f"stored {Store(args.profile).save(events)} events in '{args.profile}'")
    except ValueError as error:
        sys.exit(f"rejected: {error}. Nothing was stored.")


if __name__ == "__main__":
    main()
