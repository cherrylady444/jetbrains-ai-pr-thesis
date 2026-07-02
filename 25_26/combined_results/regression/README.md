# Regression Folder

This folder is the final merged regression folder.

Previously, the repository had two regression folders:

```text
regression/
regression1.2/
```

The final organization keeps only:

```text
25_26/combined_results/regression/
```

## Why this merge was done

`regression1.2` contained the newer and more complete empirical analysis branch:

- main all-9 merge-latency model;
- top-4 repository model;
- all-9 balanced analysis;
- top-4 balanced analysis;
- split-AI balanced analysis;
- year fixed-effects balanced analysis.

The older `regression` folder still contained important supporting files:

- enrichment script;
- R version of the main model;
- original robustness models;
- older top-4 no-contributor-experience sensitivity analysis.

Therefore, the final merge keeps `regression` as the only folder and moves the useful `regression1.2` scripts/results into it.

## Main scripts

```text
enrich_pr_metadata_for_regression.py
merge_latency_model.py
top4_repos.py
balanced_all9_repos.py
balanced_top4_repos.py
split_ai_balanced_all9_repos.py
split_ai_balanced_top4_repos.py
balanced_all9_repos_year_fe.py
balanced_top4_repos_year_fe.py
```

## Robustness and sensitivity scripts

The older robustness models remain in:

```text
robustness_models/
```

The older no-contributor-experience top-4 sensitivity script remains as:

```text
balanced_top4_projects_analysis.py
```

I kept it instead of deleting it because it documents an earlier sensitivity check. However, the main balanced top-4 script is now:

```text
balanced_top4_repos.py
```

## Results

All regression outputs are now under:

```text
regression/results/
```

This includes the final `regression1.2` outputs plus the older unique sensitivity-result folders that were already inside `regression/results`.

## Dependency logic

The scripts use relative paths from their own location. After the merge, they read the enriched dataset from:

```text
../data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv
```

and write outputs to:

```text
results/
```
