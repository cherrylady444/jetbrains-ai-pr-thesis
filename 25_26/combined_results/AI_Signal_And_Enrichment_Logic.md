# AI signal and enrichment logic — 2025-2026

This file documents the logic used in `25_26/combined_results`.

The 2025-2026 dataset is not a new AI-labeling pipeline from scratch. It starts from the 2024-2026 combined dataset and keeps only PRs created in 2025 or 2026.

The AI signal is therefore inherited from the 2024-2026 combined pipeline.

## AI signal assignment

```text
ai_pr_author = PR author login is in the repo-specific AI author list

ai_commit_level = at least one branch commit OR merge/squash commit
                  contains an AI-related pattern in:
                  - author name
                  - author email
                  - committer name
                  - committer email
                  - commit message / Co-authored-by trailer

ai_assisted = ai_pr_author OR ai_commit_level
```

## AI-related patterns checked

The commit-level signal checks repo-specific patterns such as:

```text
claude
copilot
jetbrains-junie
junie-eap
junie-agent
codex
```

Again, the patterns are repo-specific to avoid treating every possible bot-like account as AI evidence.

## Repository coverage after filtering to 2025-2026

The 2025-2026 base dataset contains:

```text
Total PRs: 6,298
AI-assisted PRs: 225
Human PRs: 6,073
```

| repo               |   total_prs |   ai_pr_author |   ai_commit_level |   ai_assisted |   human_prs |   ai_assisted_pct |
|:-------------------|------------:|---------------:|------------------:|--------------:|------------:|------------------:|
| Exposed            |         380 |              1 |                 9 |             9 |         371 |              2.37 |
| Grammar-Kit        |          15 |              0 |                 4 |             4 |          11 |             26.67 |
| MPS                |           1 |              0 |                 0 |             0 |           1 |              0    |
| amper              |           4 |              0 |                 0 |             0 |           4 |              0    |
| compose-hot-reload |         211 |              0 |                 0 |             0 |         211 |              0    |
| ideavim            |         448 |             64 |                78 |            78 |         370 |             17.41 |
| intellij-community |           1 |              0 |                 0 |             0 |           1 |              0    |
| intellij-scala     |           6 |              0 |                 1 |             1 |           5 |             16.67 |
| koog               |        1245 |              1 |                35 |            35 |        1210 |              2.81 |
| kotlin             |         346 |              0 |                 7 |             7 |         339 |              2.02 |
| kotlin-web-site    |         814 |              0 |                 9 |             9 |         805 |              1.11 |
| kotlinconf-app     |         338 |              4 |                 6 |             7 |         331 |              2.07 |
| ktor               |         735 |              2 |                41 |            41 |         694 |              5.58 |
| lets-plot          |         103 |              0 |                 1 |             1 |         102 |              0.97 |
| lets-plot-kotlin   |          21 |              0 |                 3 |             3 |          18 |             14.29 |
| lincheck           |         364 |              2 |                 2 |             2 |         362 |              0.55 |
| ring-ui            |        1047 |              0 |                22 |            22 |        1025 |              2.1  |
| skiko              |         159 |              0 |                 1 |             1 |         158 |              0.63 |
| xodus-dnq          |          60 |              0 |                 5 |             5 |          55 |              8.33 |

## Enrichment logic

The base 2025-2026 file contains the AI labels and core PR identifiers, but that is not enough for the regression model.

The enrichment script adds GitHub PR metadata needed to control for PR complexity and review context.

The enrichment is done by:

```text
25_26/combined_results/regression/enrich_pr_metadata_for_regression.py
```

It reads:

```text
25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_base.csv
```

and writes:

```text
25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv
```

## Fields added during enrichment

The main fields added are:

```text
additions
deletions
patch_size = additions + deletions
num_commits
changed_files
comments
review_comments
maintainer_can_modify
draft
github_state
github_merged
github_mergeable_state
github_base_ref
github_head_ref
github_author_association
github_fetched_at
github_api_error
```

## Why enrichment is needed

The regression should not simply compare AI-assisted PRs to human PRs without controls.

A PR may take longer to merge because it is larger, touches more files, has more commits, or receives more discussion. Without these controls, the model could wrongly attribute normal PR complexity to AI assistance.

Therefore, the enriched variables are used to construct controls such as:

```text
merge_latency_hours = merged_at - created_at
log_merge_latency = log(merge_latency_hours + 1)
patch_size = additions + deletions
log_patch_size = log(patch_size + 1)
log_num_commits = log(num_commits + 1)
changed_files
review_comments
```

The most important controls used in the final regression flow are:

```text
log_patch_size
log_num_commits
log_contributor_experience
repo fixed effects
time fixed effects
```

## Enrichment audit

Current enriched dataset:

```text
Rows: 6,298
GitHub API errors: 0
```

Missing values in main enriched fields:

| field           |   missing_values |
|:----------------|-----------------:|
| additions       |                0 |
| deletions       |                0 |
| patch_size      |                0 |
| num_commits     |                0 |
| changed_files   |                0 |
| comments        |                0 |
| review_comments |                0 |

So, for the current saved enriched file, the fields needed for the main merge-latency controls are present.
