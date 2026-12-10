---
name: judge-pr
description: Pre-filter a pull request before human review, with an AI judge that scores how clean the diff is (scope creep, duplication, noise, weak tests). Use when asked to judge, audit or pre-review a PR or a diff. It never approves or rejects.
argument-hint: "PR number or URL [--save]"
---

# Judge a PR

The judge saves reviewers time. It does not replace them: a person always makes the final call.

1. **Get the PR** into `work/`:
   ```
   gh pr view PR --json number,title,body > work/pr.json
   gh pr diff PR > work/pr.diff
   ```
   Add `-R owner/repo` if it is not the current repository. If the diff is over 2,000 lines, stop: it is too big to
   judge well, and splitting it is the finding.

2. **Run the `pr-diff-judge` agent**, telling it the two file paths, and where a checkout of the repository is if there
   is one. Without a checkout it cannot look for existing helpers, so its duplication score is weaker: say so.

3. **Check the evidence.** For each finding, confirm that the quoted line is in `work/pr.diff`. Drop the ones that
   are not, and tell the user how many you dropped.

4. **Show** the four scores and the findings, most important first, then:
   "This is a pre-filter. The decision is the reviewer's."

5. **Save the score only with `--save`**, so it counts in the metrics. Write one line to `work/judge.jsonl` and run
   `python scripts/ingest.py --profile live work/judge.jsonl`:
   `{"type":"judge","id":"PR number","judged_at":"ISO time","scope":8,"duplication":9,"noise":7,"tests":4,"findings":[]}`

Do not comment on the PR, approve it or request changes, unless the user asks for it in this conversation.
Never rank people by these scores.
