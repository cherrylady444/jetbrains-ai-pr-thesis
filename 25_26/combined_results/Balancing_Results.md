# Balancing and robustness results

This file summarizes the regression and robustness results for the 2025-2026 analysis dataset.

The combined AI variable used in the main models is:

```text
Combined AI = ai_assisted = ai_pr_author OR ai_commit_level
```

The detailed AI-signal construction and enrichment logic are documented separately in:

```text
AI_Signal_And_Enrichment_Logic.md
```

---

#### Top 9 repos: 
"ideavim", <br>
"ktor", <br>
"koog", <br>
"ring-ui", <br>
"Exposed", <br>
"kotlin-web-site", <br>
"kotlinconf-app", <br>
"kotlin", <br>
"xodus-dnq", <br>
---
#### Top 4 repos: 
"ideavim", <br>
"ktor", <br>
"koog", <br>
"ring-ui", <br>
AI/human balance by repository:
         total  ai  human
repo                     
ideavim    448  78    370
ktor       735  41    694
koog      1245  35   1210
ring-ui   1047  22   1025


***Random balancing*** gives equal AI/human counts per repo, but it does not guarantee that human PRs are similar to AI PRs in size, commits, or experience.<br>
***Nearest-neighbor balancing*** matches each AI PR to the most similar human PR (within the same repo) based on key characteristics like PR size, number of commits, and contributor experience, so the 1:1 comparison is more like-for-like; however, matches can still be imperfect and the sample becomes smaller.<br>

---

## Final Results Summary Table

| Analysis | Repos | Sample / balancing | N | AI variable | AI effect on merge latency | 95% CI | p-value | Deduction |
|---|---:|---|---:|---|---:|---:|---:|---|
| Main model | 9 | Full unbalanced dataset | 5,413 | Combined AI | +12.11% | [-18.21%, +53.66%] | 0.477 | Not significant; no robust overall AI effect. |
| Top-4 model | 4 | Full unbalanced top-4 dataset | 3,475 | Combined AI | +12.45% | [-20.27%, +58.59%] | 0.504 | Not significant; top-4 AI PRs are descriptively slower, but not after controls. |
| All-9 balanced random | 9 | 1:1 random human sample by repo | 426 | Combined AI | +25.22% | [-20.29%, +96.73%] | 0.329 | Positive but not significant. |
| All-9 matched | 9 | 1:1 nearest-neighbour matching by repo | 426 | Combined AI | -0.49% | [-33.15%, +48.13%] | 0.981 | Effect disappears after matching. |
| Top-4 balanced random | 4 | 1:1 random human sample by repo | 352 | Combined AI | +24.38% | [-25.49%, +107.64%] | 0.404 | Positive but not significant. |
| Top-4 matched | 4 | 1:1 nearest-neighbour matching by repo | 352 | Combined AI | +14.07% | [-26.87%, +77.94%] | 0.562 | Smaller and not significant after matching. |
| Robustness: split AI signal | 9 | Full unbalanced dataset | 5,413 | `ai_pr_author` | +116.43% | [+9.97%, +325.96%] | 0.025 | Significant; AI-author PRs look much slower. |
| Robustness: split AI signal | 9 | Full unbalanced dataset | 5,413 | `ai_commit_level` | -10.12% | [-38.20%, +30.72%] | 0.577 | Not significant; commit-level AI evidence does not explain latency. |

---

## Overall conclusion

Across the main model and the balanced analyses, the combined AI indicator is generally **not significantly associated** with merge latency. The estimated AI effect is usually positive, meaning AI-assisted PRs often appear slower, but this pattern is not statistically robust once AI PRs are compared to more similar human PRs.

The most important balancing result is the **nearest-neighbour matched all-9 model**, where the estimated AI effect becomes almost zero:

```text
AI effect = -0.49%
p = 0.981
```

This suggests that the apparent AI delay in less controlled comparisons may be driven by differences in PR characteristics, contributor experience, repository composition, or timing rather than AI assistance itself.

The top-4 unbalanced model shows a similar result to the full 9-repository model: AI-assisted PRs are descriptively slower, but the controlled regression does not show a statistically significant AI effect.

The only clearly significant result comes from the split-AI robustness model:

```text
ai_pr_author: significant positive effect
ai_commit_level: not significant
```

This suggests that AI-assisted PRs should not be treated as one homogeneous category. PRs authored by AI-related accounts may behave differently from human-authored PRs that only contain commit-level AI evidence.

## Thesis-level interpretation

The final empirical interpretation should be:

> The analysis does not provide robust evidence that AI-assisted PRs, as a combined category, are merged significantly faster or slower than comparable human PRs. However, there is suggestive evidence that PRs authored by AI-related accounts may experience longer merge latency. This indicates that the type of AI involvement matters and should be discussed separately.

In short:

```text
Combined AI assistance → no robust significant effect.
AI-author PRs specifically → potentially slower and worth discussing separately.
```


---

## Split-AI balanced analysis

This analysis checks whether the previous split-AI finding remains visible after balancing the data. The balancing is done using the combined AI indicator, but the regression separates the two AI signals:

```text
ai_pr_author
ai_commit_level
```

The model used is:

```text
log_merge_latency ~ ai_pr_author
                  + ai_commit_level
                  + log_patch_size
                  + log_num_commits
                  + log_contributor_experience
                  + C(repo)
                  + C(year_month)
```

### Split-AI balanced results summary

| Analysis | Repos | Sample / balancing | N | AI signal | Effect on merge latency | 95% CI | p-value | Deduction |
|---|---:|---|---:|---|---:|---:|---:|---|
| Split-AI all-9 | 9 | Full unbalanced dataset | 5,413 | `ai_pr_author` | +116.43% | [+9.97%, +325.96%] | 0.025 | Significant; AI-author PRs look slower before balancing. |
| Split-AI all-9 | 9 | Full unbalanced dataset | 5,413 | `ai_commit_level` | -10.12% | [-38.20%, +30.72%] | 0.577 | Not significant. |
| Split-AI all-9 | 9 | 1:1 random balanced sample by repo | 426 | `ai_pr_author` | +46.89% | [-36.47%, +239.63%] | 0.369 | Positive but not significant after random balancing. |
| Split-AI all-9 | 9 | 1:1 random balanced sample by repo | 426 | `ai_commit_level` | +12.14% | [-34.06%, +90.71%] | 0.672 | Not significant. |
| Split-AI all-9 | 9 | 1:1 nearest-neighbour matching by repo | 426 | `ai_pr_author` | +71.14% | [-27.73%, +305.26%] | 0.222 | Positive but not significant after matching. |
| Split-AI all-9 | 9 | 1:1 nearest-neighbour matching by repo | 426 | `ai_commit_level` | -14.46% | [-46.06%, +35.66%] | 0.507 | Not significant. |
| Split-AI top-4 | 4 | Full unbalanced top-4 dataset | 3,475 | `ai_pr_author` | +180.66% | [+43.39%, +449.34%] | 0.0026 | Significant before balancing. |
| Split-AI top-4 | 4 | Full unbalanced top-4 dataset | 3,475 | `ai_commit_level` | -22.57% | [-49.44%, +18.57%] | 0.239 | Not significant. |
| Split-AI top-4 | 4 | 1:1 random balanced sample by repo | 352 | `ai_pr_author` | +83.43% | [-27.44%, +363.74%] | 0.200 | Positive but not significant after random balancing. |
| Split-AI top-4 | 4 | 1:1 random balanced sample by repo | 352 | `ai_commit_level` | -2.75% | [-47.31%, +79.49%] | 0.929 | Not significant. |
| Split-AI top-4 | 4 | 1:1 nearest-neighbour matching by repo | 352 | `ai_pr_author` | +128.28% | [-8.91%, +472.06%] | 0.078 | Marginal at 10%, but not significant at 5%. |
| Split-AI top-4 | 4 | 1:1 nearest-neighbour matching by repo | 352 | `ai_commit_level` | -14.39% | [-50.00%, +46.56%] | 0.571 | Not significant. |

### Interpretation of split-AI balanced results

The split-AI results confirm that the two AI signals behave differently.

In the unbalanced models, `ai_pr_author` is large and statistically significant, especially in the top-4 repositories. However, after balancing and nearest-neighbour matching, the `ai_pr_author` effect becomes statistically weaker:

```text
All-9 matched ai_pr_author effect = +71.14%
p = 0.222

Top-4 matched ai_pr_author effect = +128.28%
p = 0.078
```

This means that AI-author PRs still point toward longer merge latency, but the evidence is no longer robust at the standard 5% significance level once comparable human PRs are used.

The `ai_commit_level` signal is consistently not statistically significant in all models. This suggests that commit-level AI evidence does not explain merge latency differences in this dataset.

### Split-AI conclusion

The best interpretation is:

```text
ai_pr_author:
positive and potentially important, but sensitive to balancing/matching.

ai_commit_level:
not associated with merge latency.
```

Therefore, the split-AI analysis supports the broader conclusion that AI-assisted PRs should not be treated as one homogeneous group. PRs authored by AI-related accounts may behave differently, but the evidence becomes weaker once matched human comparisons are used.


---

## Year-FE balanced analysis

This analysis repeats the balanced combined-AI models, but uses **year fixed effects** instead of **year-month fixed effects**:

```text
log_merge_latency ~ AI
                  + log_patch_size
                  + log_num_commits
                  + log_contributor_experience
                  + C(repo)
                  + C(year)
```

The purpose is to check whether the previous balanced results were affected by using very detailed month-level time controls.

### Year-FE balanced results summary

| Analysis | Repos | Sample / balancing | N | AI effect on merge latency | 95% CI | p-value | Deduction |
|---|---:|---|---:|---:|---:|---:|---|
| All-9 Year-FE | 9 | Full unbalanced dataset | 5,413 | +33.51% | [-3.16%, +84.05%] | 0.0777 | Positive and marginal at 10%, but not significant at 5%. |
| All-9 Year-FE | 9 | 1:1 random human sample by repo | 426 | +64.48% | [+6.25%, +154.64%] | 0.0256 | Significant in the random balanced sample. |
| All-9 Year-FE | 9 | 1:1 nearest-neighbour matching by repo | 426 | -2.64% | [-34.44%, +44.59%] | 0.894 | Effect disappears after matching. |
| Top-4 Year-FE | 4 | Full unbalanced top-4 dataset | 3,475 | +46.25% | [+2.42%, +108.83%] | 0.0365 | Significant before balancing/matching. |
| Top-4 Year-FE | 4 | 1:1 random human sample by repo | 352 | +52.93% | [-5.46%, +147.38%] | 0.0834 | Positive and marginal at 10%, but not significant at 5%. |
| Top-4 Year-FE | 4 | 1:1 nearest-neighbour matching by repo | 352 | +16.64% | [-23.86%, +78.69%] | 0.479 | Smaller and not significant after matching. |

### Interpretation of Year-FE balanced results

Using year fixed effects makes the AI coefficient larger in the unbalanced and random-balanced models.

For example:

```text
All-9 random balanced Year-FE effect = +64.48%
p = 0.0256

Top-4 unbalanced Year-FE effect = +46.25%
p = 0.0365
```

However, the nearest-neighbour matched results are still not significant:

```text
All-9 matched Year-FE effect = -2.64%
p = 0.894

Top-4 matched Year-FE effect = +16.64%
p = 0.479
```

This means that the stronger Year-FE results are sensitive to the choice of human comparison group. Once AI PRs are matched to more similar human PRs, the AI effect becomes weak or disappears.

### Year-FE conclusion

The Year-FE analysis shows that AI-assisted PRs can look slower when using broader time controls, especially in unbalanced or randomly balanced samples. However, this pattern does **not** survive nearest-neighbour matching.

Therefore, the main conclusion remains the same:

> The combined AI indicator does not show a robust statistically significant effect on merge latency once AI PRs are compared to similar human PRs.



---

## Strict AI-author balanced analysis

This analysis uses only PRs where the PR author itself is identified as an AI-related account. It then merges this strict AI-author dataset with the enriched combined PR dataset using `repo + pr_number`, so the model can still control for:

```text
log_patch_size
log_num_commits
log_contributor_experience
repo fixed effects
year fixed effects
```

The model used is:

```text
log_merge_latency ~ AI_AUTHOR
                  + log_patch_size
                  + log_num_commits
                  + log_contributor_experience
                  + C(repo)
                  + C(year)
```

For the ideavim-only analysis, `C(repo)` is removed because only one repository is included.

### Repo balance for strict AI-author PRs

| Repository | Total PRs | AI-author PRs | Human PRs |
|---|---:|---:|---:|
| ideavim | 448 | 64 | 384 |
| kotlin-web-site | 814 | 5 | 809 |
| kotlinconf-app | 338 | 4 | 334 |
| ring-ui | 1,047 | 3 | 1,044 |
| lets-plot-kotlin | 21 | 3 | 18 |
| lincheck | 364 | 2 | 362 |
| ktor | 735 | 2 | 733 |
| koog | 1,245 | 1 | 1,244 |
| intellij-scala | 6 | 1 | 5 |
| Exposed | 380 | 1 | 379 |

Most strict AI-author PRs are concentrated in `ideavim`:

```text
ideavim = 64 out of 86 AI-author PRs
```

Therefore, the all-repository strict AI-author result should be interpreted carefully, because it is heavily influenced by `ideavim`.

### Strict AI-author results summary

| Analysis scope | Sample / balancing | N | Repos | AI-author PRs | Human PRs | AI-author effect on merge latency | 95% CI | p-value | Deduction |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| All available AI-author PRs | Full unbalanced dataset | 6,298 | 19 | 86 | 6,212 | +72.97% | [+1.03%, +196.13%] | 0.0458 | Significant, but barely; AI-author PRs look slower before matching. |
| All available AI-author PRs | 1:1 random human sample by repo | 172 | 10 | 86 | 86 | +314.87% | [+60.46%, +972.66%] | 0.0033 | Very large and significant, but random balancing is weaker than matching. |
| All available AI-author PRs | 1:1 nearest-neighbour matching by repo | 172 | 10 | 86 | 86 | +27.35% | [-34.29%, +146.83%] | 0.4739 | Not significant; the effect weakens strongly after matching. |
| Highest AI-author repo only: ideavim | Full unbalanced dataset | 448 | 1 | 64 | 384 | +275.78% | [+112.51%, +564.50%] | 0.000005 | Strong and significant ideavim-specific effect. |
| Highest AI-author repo only: ideavim | 1:1 random human sample | 128 | 1 | 64 | 64 | +522.81% | [+164.73%, +1365.24%] | 0.000028 | Very large and significant. |
| Highest AI-author repo only: ideavim | 1:1 nearest-neighbour matching | 128 | 1 | 64 | 64 | +146.24% | [+24.50%, +387.02%] | 0.0096 | Still significant after matching; strongest strict AI-author evidence. |

### Interpretation of strict AI-author results

The strict AI-author analysis gives a more nuanced result than the combined-AI models.

For all available AI-author PRs, AI-author PRs appear slower in the unbalanced and randomly balanced models. However, once each AI-author PR is matched to a more similar human PR from the same repository, the effect becomes smaller and statistically insignificant:

```text
All-repository matched AI-author effect = +27.35%
p = 0.4739
```

This means that across all repositories, the evidence is **not robust after matching**.

The ideavim-only result is different. In `ideavim`, the AI-author effect remains large and statistically significant even after nearest-neighbour matching:

```text
ideavim matched AI-author effect = +146.24%
p = 0.0096
```

This suggests that AI-author PRs in `ideavim` are associated with substantially longer merge latency. However, because most AI-author PRs come from `ideavim`, this should be treated as a **repository-specific finding**, not as proof that AI-author PRs are always slower across all JetBrains repositories.

### Strict AI-author conclusion

The strict AI-author results suggest:

```text
All repositories together:
AI-author PRs look slower, but the effect is not robust after matching.

ideavim only:
AI-author PRs remain significantly slower even after matching.
```

Therefore, the best interpretation is:

> AI-author PRs show a strong slowdown in `ideavim`, but this effect does not generalize robustly across all repositories once matching is applied.

