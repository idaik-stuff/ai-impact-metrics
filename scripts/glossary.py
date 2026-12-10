"""What each metric means, in plain words. {values} come from config.json."""

TERMS = {
    "PR (pull request)": "A proposed code change that someone else reviews before it goes in.",
    "Median": "The middle value: half are above it and half below. One extreme case doesn't distort it.",
    "Hotfix": "An urgent deployment to repair something that broke.",
}

METRICS = {
    "lead_time": "From the first commit until the code is in production.",
    "deploy_frequency": "How many times we put changes into production, not counting hotfixes.",
    "pickup_time": "From opening a PR until someone else starts reviewing it.",
    "review_time": "From the first review until the PR is approved.",
    "idle_prs": "Share of reviewed PRs that waited more than {idle_pr_hours} hours for their first review.",
    "change_failure_rate": "Share of deployments that caused an incident.",
    "restore_time": "From the start of an incident until it is solved.",
    "oversized_prs": "Share of PRs that change more than {pr_line_limit} lines. Big PRs are hard to review well.",
    "iterations": "Commits added after opening the PR. Many suggest an unclear spec or code nobody checked first.",
    "revert_rate": "Share of merged PRs whose only purpose was to undo an earlier one.",
    "clean_lead_time": "From opening the PR until production, counting only PRs with no hotfix in the following "
                       "{hotfix_window_hours} hours.",
    "code_survival": "Share of merged lines still unchanged 14 days later. The rest were rewritten or deleted. "
                     "In brackets, the number of lines.",
    "satisfaction": "How satisfied the team says it is, from 1 to 5, in an anonymous survey.",
    "focus": "How much uninterrupted time the team says it has, from 1 to 5, in the same survey.",
    "negative_comments": "Share of survey comments with a negative tone, as labelled by AI.",
    "coding_time": "From the first commit until the PR is opened.",
    "deploy_time": "From merging the PR until it is in production.",
    "reviewer_concentration": "Share of reviews done by the two people who review most. High means a bottleneck risk.",
    "rework_rate": "Share of deployments that were hotfixes.",
    "pr_size": "Lines added plus lines deleted in a PR.",
    "judge_score": "How clean the code changes are, from 1 to 10, according to an AI that looks at scope, duplication, "
                   "noise and tests.",
    "merged_prs": "How many PRs get merged. It measures activity, not value: with AI it is easy to inflate.",
}


def render(metrics, sections, cfg):
    """Return the glossary as Markdown lines, in the same order as the report."""
    lines = ["", "## Glossary", "", "| Term | What it means |", "|---|---|"]
    lines += [f"| **{term}** | {meaning} |" for term, meaning in TERMS.items()]
    for layer, name in sections:
        lines += ["", f"### {name}: what it measures", "", "| Metric | What it means |", "|---|---|"]
        lines += [f"| {m['label']} | {METRICS[key].format(**cfg)} |"
                  for key, m in metrics.items() if m["layer"] == layer]
    return lines
