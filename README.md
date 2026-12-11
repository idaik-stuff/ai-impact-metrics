# AI impact metrics

Claude Code skills and agents that measure what AI really does for a software team, beyond counting pull requests.

AI makes activity cheap: merged PRs go up almost by themselves. So this looks at three layers, **flow** (DORA),
**quality** (what happens to the code after the PR opens) and **experience** (SPACE, through pulse surveys), and only
takes a result seriously when all three move the same way. Everything is at team level, never per person.

I built a first version of this idea for a team I led, on Azure DevOps, Jira and Microsoft Teams. This is a
rebuild from scratch for GitHub. It contains no code or data from that company, and the demo data is fictional.

## Try it

You need Python 3.12 or later. Nothing to install, no AI involved:

```
python scripts/demo.py --labels
python scripts/compute.py --profile demo --week 2026-11-23
python scripts/render.py demo/report-draft.md
```

With [Claude Code](https://code.claude.com), open this folder and type `/weekly-metrics demo`. The agents classify the
data and write the report themselves.

## What's inside

| Skill | What it does |
|---|---|
| `/weekly-metrics` | The weekly report: collects, classifies, computes, finds the bottlenecks |
| `/collect-delivery-data` | Loads real data from a GitHub repository |
| `/judge-pr` | Pre-filters a PR before human review. A person makes the final call |
| `/quality-retro` | Prepares the monthly team conversation on three quality KPIs |

| Agent | Its one job |
|---|---|
| `incident-classifier` | Did a deployment cause this incident? |
| `pulse-analyst` | Sentiment and theme of anonymous comments |
| `pr-diff-judge` | Scores a diff on scope, duplication, noise and tests |
| `report-reviewer` | Challenges the report before anyone reads it |

## Judge every PR

`.github/workflows/judge.yml` runs the judge when you open or update a PR, and leaves one comment: how many lines it
changes, four scores, and each problem with the line that shows it. It never approves or blocks.

To use it, add a repository secret called `ANTHROPIC_API_KEY`. Each run costs money, so it only judges PRs opened by
the owner of the repository.

**Recommended model: Claude Haiku 5.5**, for its balance of quality and cost. It is the default. In the judge evals it
did as well as Sonnet 5.5, at about a tenth of the price:

| Model | Evals passed | Cost of one small PR |
|---|---|---|
| **Haiku 5.5** | 5 of 5 | about $0.002 |
| Sonnet 5.5 | 5 of 5 | about $0.017 |

Measured in December 2026 on a 13-line PR, with part of the prompt already cached. Larger PRs cost more. To change the
model, edit `model` in `.claude/agents/pr-diff-judge.md`.

## Other systems

[`adapters/azure-jira-teams`](adapters/azure-jira-teams) is the same design on Azure DevOps, Jira and Microsoft Teams,
through MCP. The connections are not tested, because I no longer have access to those systems.

## How it works

```mermaid
flowchart LR
    GH[GitHub] --> G{{Validate and redact}}
    P[Pulse survey] --> G
    G --> DB[(SQLite)]
    DB --> A[Agents classify] --> G
    DB --> C[Scripts compute]
    C --> W[Claude writes the draft] --> R[Agent reviews it] --> F{{Render}} --> REP[Report]
```

## Design decisions

- **No model produces a number.** Claude writes `{{lead_time}}` instead of a figure, and the renderer rejects a draft
  with any digit in it. The rule is enforced, not requested.
- **Privacy at the door.** All data enters through one function that masks personal data and replaces logins with
  pseudonyms. Survey fields that could hold a name are rejected, and small groups are not reported.
- **"No data" is not zero.** Without an incident source, change failure rate is empty, not perfect. Small samples say
  `insufficient data`.
- **The judge is tested.** `python evals/judge/run.py` runs it on PRs with known problems, including one that tries to
  talk it into a perfect score.
- **The judge has to show its evidence.** A script drops any problem whose quoted line is not in the PR.
- **A PR doesn't write its own judge.** The judge's instructions come from the main branch, it can only read files, and
  it never sees the permission to comment.
- **PR count doesn't vote.** It is shown, but it can't make a week look better.

## Limits

- It shows direction, not proof. With a small team, weekly numbers are noisy, and nothing here isolates the effect of
  AI from everything else that changed.
- It doesn't measure the saving itself, or its cost. For that you need to trace the agents: sessions, retries and
  tokens, which Claude Code can export [through OpenTelemetry](https://code.claude.com/docs/en/monitoring-usage).
- Redaction finds emails, links, phone numbers, mentions and the names listed in `redact_names`. It will miss others.
- Times are calendar hours, so weekends count. A rebase after opening a PR inflates `iterations`.
- Someone with write access can still edit the workflow file in their PR. It is a pre-filter, not a security control.
- The judge evals are five small cases: a safety net, not a benchmark.

## Tests

`python -m unittest discover -s tests`
