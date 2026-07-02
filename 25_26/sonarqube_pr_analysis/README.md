# SonarQube PR-Level Analysis for IdeaVim Matched Pairs

This folder contains the files needed to run PR-level SonarQube analysis for the IdeaVim matched-pair comparison.

## Files

- `selected_10_ideavim_pairs.csv` — pilot set used to validate the method.
- `selected_64_ideavim_pairs.csv` — full IdeaVim nearest-neighbour matched set: 64 AI-author PRs and 64 matched human PRs.
- `run_sonarqube_for_selected_pairs.py` — script that checks out each PR, extracts changed analyzable source files, runs Docker SonarScanner, and writes CSV results.
- `RUN_FULL_64.md` — concise commands for running the full analysis on the VM.

## Important method notes

- Java files are excluded with `-Dsonar.exclusions=**/*.java`, consistent with the baseline scan.
- The script analyzes changed `.kt` and `.kts` files only.
- Some PRs may be skipped if they do not contain analyzable source files. This should be reported as an exclusion, not as a failed thesis result.
- Historical PRs may not contain the Gradle SonarQube task, so the script uses the standalone Docker SonarScanner CLI.

## Main full-run command

```bash
cd ~/sonarqube_pr_analysis
python3 run_sonarqube_for_selected_pairs.py \
  --repo ~/ideavim \
  --pairs selected_64_ideavim_pairs.csv \
  --sonar-url http://localhost:9000 \
  --results-dir results_full_64
```
