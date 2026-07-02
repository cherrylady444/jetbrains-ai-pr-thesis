# AI-Assisted Pull Requests in JetBrains Repositories

This repository contains the code, intermediate datasets, regression outputs, figures, and SonarQube side analysis used for a bachelor thesis on AI-assisted pull requests in JetBrains GitHub repositories.

The main empirical unit is the pull request. The project labels PRs as AI-assisted when either the PR author is a repo-specific AI-related account or at least one relevant commit contains an AI-related signal in author, committer, email, or commit-message/co-author metadata.

## Repository structure

```text
24_26/
  commit_level/          # commit-level AI co-authorship extraction for 2024-2026
  pr_author_level/       # PR-author-level AI account extraction for 2024-2026
  combined_results/      # combined AI-assisted PR dataset for 2024-2026

25_26/
  combined_results/      # filtered/enriched 2025-2026 dataset and regression inputs
  pr_author_level/       # strict AI-author analysis and matched comparisons
  sonarqube_pr_analysis/ # IdeaVim matched-pair SonarQube side analysis
  figures/               # thesis/presentation figures generated from the results
  create_figures.py      # figure-generation script
```

## Main thesis dataset

The main analysis uses the 2025-2026 enriched PR dataset:

```text
25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv
```

The core AI-labeling logic is documented in:

```text
25_26/combined_results/AI_Signal_And_Enrichment_Logic.md
```

The regression result logic is summarized in:

```text
25_26/combined_results/Regression_Results_Overview.md
25_26/combined_results/Balancing_Results.md
```

## Main scripts

The most important scripts are:

```text
24_26/combined_results/build_combined_ai_assisted_pr_dataset.py
25_26/combined_results/regression/enrich_pr_metadata_for_regression.py
25_26/combined_results/regression/merge_latency_model.py
25_26/combined_results/regression/balanced_all9_repos.py
25_26/combined_results/regression/balanced_top4_repos.py
25_26/combined_results/regression/split_ai_balanced_all9_repos.py
25_26/combined_results/regression/split_ai_balanced_top4_repos.py
25_26/pr_author_level/balanced_ai_author_merge_latency_with_enriched_controls.py
25_26/create_figures.py
```

## Reproducibility

Install the Python dependencies:

```bash
pip install -r requirements.txt
```

Some collection/enrichment scripts call the GitHub API. For those scripts, create a GitHub token and expose it only as an environment variable:

```bash
export GITHUB_TOKEN="your_token_here"
```

Do not hard-code API tokens in scripts, command logs, notebooks, or Markdown files.

The regression scripts use relative paths from their own folders. For example:

```bash
python3 25_26/combined_results/regression/merge_latency_model.py
python3 25_26/combined_results/regression/balanced_all9_repos.py
python3 25_26/create_figures.py
```

## SonarQube side analysis

The SonarQube analysis is a side analysis focused on IdeaVim matched PR pairs, not the main causal/statistical model. Its method and commands are documented in:

```text
25_26/sonarqube_pr_analysis/README.md
25_26/sonarqube_pr_analysis/RUN_FULL_64.md
```

For public release, raw SonarQube scanner logs were removed because they can contain local machine paths and authentication tokens. The CSV outputs needed for reporting the side analysis are retained.

## Data/privacy note

The datasets are derived from publicly accessible GitHub repository metadata from JetBrains repositories. This repository keeps the analysis-ready datasets and result tables, while omitting raw scanner logs and the raw PR-commit identity cache.

## License

No license is included by default. 
