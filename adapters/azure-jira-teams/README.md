# Adapter: Azure DevOps, Jira and Microsoft Teams

The same metrics, taken from the systems my first version used. Only what changes is here: the metrics, the privacy
rules, the report and the demo come from the main project.

It is a rebuild from my notes. It contains no code or data from that company.

## What has been tested

| Part | State |
|---|---|
| Privacy hook, copy check and `enrich_git.py` | Tested with invented examples |
| Connection to Azure DevOps, Jira and Teams | **Not tested:** I no longer have those accounts. Server addresses and tool names come from their documentation, December 2026 |
| `pipelines/pr-checks.yml` | **Not tested:** it needs an Azure DevOps project |

Read it as a design, and expect to adjust the connections before using it on a real team.

## What changes

| File | Why |
|---|---|
| `.mcp.json` | One MCP server per system |
| `.claude/settings.json` | Turns on the hook, and blocks the Azure DevOps tools that write |
| `hooks/guard_mcp.py` | Masks survey answers before Claude sees them, and keeps a copy of the rest |
| `scripts/reconcile.py` | With MCP the data passes through the model, so this checks every id and date against that copy |
| `scripts/enrich_git.py` | Takes PR sizes from Git instead of asking the model |
| `collect-delivery-data`, `judge-pr` | The same skills, for these systems |
| `pipelines/pr-checks.yml` | PR size warning and AI judge, for Azure Pipelines |

## Install

From the root of a fresh clone, in Bash (Git Bash on Windows):

```
cp -r adapters/azure-jira-teams/. .
```

This replaces two skills and this project's README with the adapter's. Then:

1. Set the environment variable `ADO_ORG` to your Azure DevOps organization. `.mcp.json` is written for Windows: on
   macOS or Linux, change `"command": "cmd"` to `"npx"` and remove `"/c", "npx"` from `args`.
2. Open the folder in Claude Code and type `/weekly-metrics demo`, which needs no accounts, or
   `/weekly-metrics live 2026-11-23` once the connections work.

Give it read-only accounts. The settings block writing to Azure DevOps and start the Teams server as read-only, but
for Jira there is only an instruction to the model.
