---
name: collect-delivery-data
description: Load real delivery data from a GitHub repository (pull requests, deployments, incidents, pulse surveys, code survival) into the metrics database. Use before a live weekly report, or when asked to refresh or load the team's data.
argument-hint: "owner/repo YYYY-MM-DD [local clone path]"
---

# Collect delivery data

Everything here is read-only for GitHub. Data goes to the `live` profile, never to `demo`.

1. **Work out the dates.** The report covers one week, Monday to Sunday, and compares it with the four weeks before.
   `SINCE` is the Monday five weeks before the end of the report week.

2. **Check the sources** in `config.json`. Remove from `sources`, in `config.local.json`, any source this team does not
   have. An absent source must read "no data": left in the list, it would look like zero incidents.

3. **GitHub:**
   ```
   python scripts/collect_github.py --repo OWNER/REPO --since SINCE --out work/github.jsonl
   python scripts/ingest.py --profile live work/github.jsonl
   ```
   Ask which applies if you don't know: the team deploys on every merge (`--deployments merges`, the default) or
   through releases (`--deployments releases`). The wrong one makes the deployment metrics meaningless.

4. **Code survival**, only with a local clone whose main branch is up to date:
   ```
   python scripts/survival.py --repo PATH --branch main --as-of LAST_DAY_OF_WEEK --out work/survival.jsonl
   python scripts/ingest.py --profile live work/survival.jsonl
   ```

5. **Pulse survey**, only if the user gives an anonymous export. Convert each answer to one line and pipe it straight
   into `ingest.py --profile live -`, so nothing unredacted is written to disk:
   `{"type":"pulse","id":"2026-w48-1","submitted_at":"2026-11-27","satisfaction":4,"focus":3,"comment":"..."}`
   If the export has names or emails, stop and ask for one without them.

6. **Report** how many events of each type were stored, and which sources are missing.
