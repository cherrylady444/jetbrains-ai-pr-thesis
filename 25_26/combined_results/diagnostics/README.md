# Diagnostics scripts

These scripts are not part of the main analysis pipeline. They are small checks for the enriched 2025-2026 file.

## `check_enrichment_errors.py`

Checks whether any rows in `all_repos_ai_assisted_prs_2025_2026_enriched.csv` have a non-empty `github_api_error`.

Run from `25_26/combined_results`:

```bash
python3 diagnostics/check_enrichment_errors.py
```

## `inspect_enriched_pr.py`

Shows the enrichment fields for one specific PR. By default it keeps the previous temporary check for `koog` PR `1925`.

Run from `25_26/combined_results`:

```bash
python3 diagnostics/inspect_enriched_pr.py
```

To inspect another PR:

```bash
REPO=ideavim PR_NUMBER=123 python3 diagnostics/inspect_enriched_pr.py
```
