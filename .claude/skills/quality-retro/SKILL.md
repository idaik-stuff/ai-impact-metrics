---
name: quality-retro
description: Prepare the monthly team retro on code quality with AI, built on three KPIs (commits after the PR opens, 14-day code survival, lead time without rework). Use when asked for the monthly quality review, the quality KPIs or a retro on how the team works with AI.
argument-hint: "demo | live [any date in the last week of the month]"
---

# Monthly quality retro

The goal is a good conversation, for coaching and never for scoring. Nobody is named or compared.

1. **Use the weekly data.** Run `python scripts/compute.py --profile <profile> --week <date>` for each of the last four
   weeks, oldest first, reading `work/metrics.json` after each one. If the database is empty, run `weekly-metrics` first.

2. **Read the three KPIs together.** One alone proves nothing:

| KPI | Key | If it gets worse, ask |
|---|---|---|
| Commits after the PR opens | `iterations` | Was the spec vague? Did anyone run it locally first? |
| 14-day code survival | `code_survival` | What did we rewrite, and could the spec have caught it? |
| Lead time without rework | `clean_lead_time` | Are we faster, or just faster at opening PRs? |

3. **Write `work/retro.md`**, one page:
   - **What we see:** the weekly trend of each KPI, as `better`, `worse`, `flat` or `insufficient data`. Copy any figure
     exactly as it appears in `metrics.json`, rounded to one decimal, with its sample size.
   - **What we don't know:** small samples, missing sources, anything else that changed that month.
   - **Three questions for the team**, open ones, about how we specify and review. One of them about judgement:
     could each of us explain why the code we merged is structured that way?
   - **One experiment** for next month, and the KPI that would show it worked.

4. Read it back once looking for anything that points at a person ("the new developer", "whoever reviewed"), and remove it.
