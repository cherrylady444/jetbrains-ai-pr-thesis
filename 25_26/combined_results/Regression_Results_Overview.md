# Regression results overview

This file is only a map of the result logic. The detailed numerical results are in `Balancing_Results.md`.

## 1. Main combined-AI analysis

The main treatment is:

```text
AI = ai_assisted
AI = 1 if ai_pr_author = 1 OR ai_commit_level = 1
```

The main regression asks whether AI-assisted PRs have different merge latency after controlling for PR size, number of commits, contributor experience, repository differences, and time differences.

The main result is not statistically significant. AI-assisted PRs often look descriptively slower, but the result is not robust once controls and matched human comparisons are used.

## 2. Top-4 repository analysis

The top-4 analysis focuses on the repositories with the largest AI-assisted sample:

```text
ideavim
ktor
koog
ring-ui
```

This checks whether the result changes when the model focuses on the repositories where AI usage is less sparse.

The top-4 result is similar to the all-9 result: AI PRs are descriptively slower, but the controlled combined-AI result is not statistically significant.

## 3. Balanced random analysis

Random balancing keeps all AI PRs and samples the same number of human PRs within each repository.

This makes the AI and human counts equal by repository, but it does not guarantee that the human PRs are similar to the AI PRs in size, number of commits, or contributor experience.

Therefore, random balancing is useful as a first robustness check, but it is weaker than matching.

## 4. Nearest-neighbour matched analysis

Nearest-neighbour matching compares each AI PR to a more similar human PR from the same repository.

The matching uses PR characteristics such as:

```text
patch size
number of commits
contributor experience
```

This is the most important robustness check because it asks whether the AI result remains after comparing AI PRs to more similar human PRs.

The main combined-AI effect disappears or becomes clearly non-significant after matching.

## 5. Split-AI robustness analysis

The split-AI analysis separates the two AI signals:

```text
ai_pr_author
ai_commit_level
```

This matters because PRs authored by AI-related accounts may behave differently from human-authored PRs that only contain commit-level AI evidence.

The results suggest:

```text
ai_pr_author: positive and potentially important, but sensitive to balancing/matching
ai_commit_level: consistently not statistically significant
```

So AI-assisted PRs should not be treated as one homogeneous group in the thesis interpretation.

## 6. Strict AI-author analysis

The strict AI-author analysis uses only PRs where the PR author itself is an AI-related account.

Across all repositories, the AI-author effect becomes weaker and not robust after matching.

For `ideavim`, however, the AI-author result remains strong and statistically significant even after matching.

The correct interpretation is therefore repository-specific:

```text
AI-author PRs are strongly slower in ideavim,
but this should not be generalized automatically to all JetBrains repositories.
```

## 7. Year fixed effects analysis

The year-FE models use year fixed effects instead of year-month fixed effects.

Some year-FE models show larger and sometimes significant positive AI effects before matching.

However, the nearest-neighbour matched year-FE results are still not significant.

So the final combined-AI conclusion remains unchanged:

```text
The combined AI indicator does not show a robust statistically significant effect on merge latency once AI PRs are compared to similar human PRs.
```

## Final thesis-level interpretation

The safest interpretation is:

> The analysis does not provide robust evidence that AI-assisted PRs, as a combined category, are merged significantly faster or slower than comparable human PRs. However, PRs authored by AI-related accounts may behave differently, especially in ideavim, suggesting that the type of AI involvement matters.
---

## Regression folder organization

The final repository keeps only one regression folder:

```text
25_26/combined_results/regression/
```

The previous `regression` folder was merged into `regression` because it contained the newer all-9, top-4, balanced, split-AI, and Year-FE analyses. The older `regression` folder was not deleted because it also contained the enrichment script, R model version, and earlier robustness/sensitivity scripts.

Therefore, the final logic is:

```text
regression = final merged location for all 2025-2026 regression code and outputs
regression = removed after merge
```

