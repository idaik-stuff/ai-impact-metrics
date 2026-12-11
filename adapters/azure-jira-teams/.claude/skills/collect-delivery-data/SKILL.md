---
name: collect-delivery-data
description: Load real delivery data from Azure DevOps (pull requests, deployments), Jira (incidents) and Microsoft Teams (anonymous pulse surveys), through MCP, into the metrics database. Use before a live weekly report, or when asked to refresh or load the team's data.
argument-hint: "YYYY-MM-DD [local clone path]"
---

# Collect delivery data

Read-only: never create, edit, comment or approve anything in these systems. Data goes to the `live` profile.

The data passes through you on its way to the database, so **copy ids and dates character by character**: do not
reformat a date, convert a time zone or round anything. A script compares them with the source. If a value is missing,
leave the field out. Never estimate it.

1. **Prepare.** Delete the files in `work/mcp/` from the last run. The report covers one week, Monday to Sunday, and the
   four weeks before it. Ask for whatever `config.local.json` does not say: Azure DevOps project, repository and
   deployment pipeline, Jira project and incident type, Teams channel of the survey. Offer to save the answers there,
   under `"places"`. Remove from `sources` any source the team does not have.

2. **Azure DevOps** (`mcp__ado__*`). Write to `work/delivery.jsonl`, one line each:
   - Completed pull requests to the main branch. Use the threads for the first review: the first comment or vote by
     a person other than the author.
     `{"type":"pull_request","id":"412","author":"...","created_at":"...","merged_at":"...","first_review_at":"...","reviewers":["..."],"merge_commit":"...","is_revert":false,"is_hotfix":false}`
   - Successful runs of the deployment pipeline to production. `is_hotfix` if the run or its branch says so.
     `{"type":"deployment","id":"9001","deployed_at":"...","is_hotfix":false}`

3. **Jira** (`mcp__atlassian__*`). Add incident tickets to the same file:
   `{"type":"incident","id":"OPS-77","opened_at":"...","resolved_at":"...","summary":"..."}`

4. **Check and store:**
   ```
   python scripts/reconcile.py work/delivery.jsonl
   python scripts/enrich_git.py --repo PATH --in work/delivery.jsonl --out work/delivery.enriched.jsonl
   python scripts/ingest.py --profile live work/delivery.enriched.jsonl
   ```
   If `reconcile.py` finds differences, fix those lines from the source and run it again. Never skip it.
   `enrich_git.py` fills in the PR sizes and first commits from an up-to-date local clone.

5. **Code survival**, with the same clone:
   ```
   python scripts/survival.py --repo PATH --branch main --as-of LAST_DAY_OF_WEEK --out work/survival.jsonl
   python scripts/ingest.py --profile live work/survival.jsonl
   ```

6. **Teams survey** (`mcp__msgraph__*`). A hook masks names before you see the answers. Pipe the answers straight into
   `python scripts/ingest.py --profile live -`, without writing them to a file. Number them in order, `2026-w48-1`,
   never with the message id:
   `{"type":"pulse","id":"2026-w48-1","submitted_at":"2026-11-27","satisfaction":4,"focus":3,"comment":"..."}`
   For `submitted_at` use only the date. If you can still see who wrote an answer, stop and tell the user: the survey
   is not anonymous, or the hook is not running.

7. **Clean up:** delete `work/mcp/`, which holds unmasked data. Report how many events of each type were stored and
   which sources are missing.
