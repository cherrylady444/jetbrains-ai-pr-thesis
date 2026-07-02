# AI signal assignment logic — 2024-2026

This file documents how the AI-assisted PR label is constructed in `24_26/combined_results`.

The important point is that I do **not** use only the PR author and I do **not** use only commit co-author information. I use a union of two signals:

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

## Why the merge/squash commit is included

This is important because some GitHub PRs are squash-merged. In that case, the final merge/squash commit can contain the AI evidence even when the original PR branch commits do not show it clearly.

Therefore, the pipeline checks both:

```text
1. branch commits from /pulls/{PR}/commits
2. the merge/squash commit from merge_commit_sha
```

This makes the AI signal more complete than a simple branch-commit-only check.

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

The patterns are repo-specific on purpose. I only check AI accounts/names that were relevant for the corresponding repository, to avoid making the AI label too broad and increasing false positives.

## Repository coverage

The 2024-2026 combined dataset covers 19 repositories:

```text
Exposed
Grammar-Kit
MPS
amper
compose-hot-reload
ideavim
intellij-community
intellij-scala
koog
kotlin
kotlin-web-site
kotlinconf-app
ktor
lets-plot
lets-plot-kotlin
lincheck
ring-ui
skiko
xodus-dnq
```

## AI-assisted PR summary by repository

| repo               |   total_prs |   ai_pr_author |   ai_commit |   ai_assisted |   ai_assisted_pct |
|:-------------------|------------:|---------------:|------------:|--------------:|------------------:|
| Exposed            |         736 |              1 |           9 |             9 |              1.22 |
| Grammar-Kit        |          35 |              0 |           4 |             4 |             11.43 |
| MPS                |           2 |              0 |           0 |             0 |              0    |
| amper              |          12 |              0 |           0 |             0 |              0    |
| compose-hot-reload |         226 |              0 |           0 |             0 |              0    |
| ideavim            |         607 |             64 |          78 |            78 |             12.85 |
| intellij-community |           5 |              0 |           0 |             0 |              0    |
| intellij-scala     |           9 |              0 |           1 |             1 |             11.11 |
| koog               |        1245 |              1 |          35 |            35 |              2.81 |
| kotlin             |         357 |              0 |           7 |             7 |              1.96 |
| kotlin-web-site    |        1408 |              0 |           9 |             9 |              0.64 |
| kotlinconf-app     |         406 |              4 |           6 |             7 |              1.72 |
| ktor               |        1303 |              2 |          41 |            41 |              3.15 |
| lets-plot          |         209 |              0 |           1 |             1 |              0.48 |
| lets-plot-kotlin   |          42 |              0 |           3 |             3 |              7.14 |
| lincheck           |         439 |              2 |           2 |             2 |              0.46 |
| ring-ui            |        2162 |              0 |          22 |            22 |              1.02 |
| skiko              |         230 |              0 |           1 |             1 |              0.43 |
| xodus-dnq          |         102 |              0 |           5 |             5 |              4.9  |

## PRs per year

This is the result of `prs_per_year.py` on the 2024-2026 combined dataset.

|   year |   total_prs |   ai_prs |   ai_pr_author |   ai_commit_level |   human_prs |   ai_pct |
|-------:|------------:|---------:|---------------:|------------------:|------------:|---------:|
|   2024 |        3237 |        0 |              0 |                 0 |        3237 |     0    |
|   2025 |        4270 |       78 |             37 |                77 |        4192 |     1.83 |
|   2026 |        2028 |      147 |             37 |               147 |        1881 |     7.25 |

## Why I focus the regression on 2025-2026

The 2024 data contains 3,237 merged PRs, but it contains **0 AI-assisted PRs** according to the current detection logic.

That creates a problem for the regression because 2024 does not contribute treated observations. If I include 2024 in the main merge-latency model, the model mostly learns from a large human-only baseline year while the AI signal appears only later.

Therefore, the main analysis period is restricted to:

```text
2025-2026
```

This keeps the period where AI-assisted PRs actually appear:

```text
2025: 78 AI-assisted PRs
2026: 147 AI-assisted PRs
```

So the 2025-2026 subset is better aligned with the actual empirical question: whether PRs with detected AI assistance differ from comparable human PRs during the period where AI assistance is observable in the data.
