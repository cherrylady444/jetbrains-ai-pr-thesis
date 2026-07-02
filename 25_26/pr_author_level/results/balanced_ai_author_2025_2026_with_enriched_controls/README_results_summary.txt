STRICT AI-AUTHOR BALANCED ANALYSIS WITH ENRICHED CONTROLS
========================================================

This analysis merges the strict AI-author dataset with the enriched combined PR dataset by repo + pr_number.
Therefore, patch_size and num_commits are available and included in the regression/matching.

Recommended interpretation:
- Treat the all-available AI-author analysis as the main analysis.
- Treat the highest-repository-only analysis as a scope sensitivity check.
- The nearest-neighbour matched sample is more meaningful than the random balanced sample.

Overall repo balance:
                    total  ai_author  human
repo                                       
ideavim               448         64    384
kotlin-web-site       814          5    809
kotlinconf-app        338          4    334
ring-ui              1047          3   1044
lets-plot-kotlin       21          3     18
lincheck              364          2    362
ktor                  735          2    733
koog                 1245          1   1244
intellij-scala          6          1      5
Exposed               380          1    379
Grammar-Kit            15          0     15
MPS                     1          0      1
amper                   4          0      4
compose-hot-reload    211          0    211
intellij-community      1          0      1
kotlin                346          0    346
lets-plot             103          0    103
skiko                 159          0    159
xodus-dnq              60          0     60

Combined model summary:
                         sample  rows  repos  ai_author_prs  human_prs  ai_author_percent_effect  ai_author_percent_ci_low  ai_author_percent_ci_high  ai_author_p_value  r_squared                                                                                                           formula                      analysis_scope
        00_unbalanced_reference  6298     19             86       6212                 72.965036                  1.026728                 196.128604           0.045804   0.274049 log_merge_latency ~ AI_AUTHOR + log_patch_size + log_num_commits + log_contributor_experience + C(repo) + C(year)         all_available_ai_author_prs
01_balanced_1to1_by_repo_random   172     10             86         86                314.871846                 60.459883                 972.658443           0.003329   0.234345 log_merge_latency ~ AI_AUTHOR + log_patch_size + log_num_commits + log_contributor_experience + C(repo) + C(year)         all_available_ai_author_prs
02_matched_1to1_by_repo_nearest   172     10             86         86                 27.353311                -34.291789                 146.831644           0.473895   0.253950 log_merge_latency ~ AI_AUTHOR + log_patch_size + log_num_commits + log_contributor_experience + C(repo) + C(year)         all_available_ai_author_prs
        00_unbalanced_reference   448      1             64        384                275.778957                112.506360                 564.496931           0.000005   0.420435           log_merge_latency ~ AI_AUTHOR + log_patch_size + log_num_commits + log_contributor_experience + C(year) highest_ai_author_repo_only_ideavim
01_balanced_1to1_by_repo_random   128      1             64         64                522.806563                164.726911                1365.238320           0.000028   0.280920           log_merge_latency ~ AI_AUTHOR + log_patch_size + log_num_commits + log_contributor_experience + C(year) highest_ai_author_repo_only_ideavim
02_matched_1to1_by_repo_nearest   128      1             64         64                146.238367                 24.498302                 387.021368           0.009607   0.269858           log_merge_latency ~ AI_AUTHOR + log_patch_size + log_num_commits + log_contributor_experience + C(year) highest_ai_author_repo_only_ideavim
