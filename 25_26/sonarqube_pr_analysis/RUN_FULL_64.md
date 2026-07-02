# Run Full 64-Pair IdeaVim SonarQube Analysis

## 1. Copy updated files to the VM

From PowerShell on your laptop, run:

```powershell
scp -r "<local-path>\V_Final\25_26\pr_author_level\sonarqube_pr_analysis" <vm-user>@<vm-host>:/path/to/your/home/
```

If the folder already exists on the VM, this updates/adds the files.

## 2. Prepare the VM terminal

SSH into the VM and go to the folder:

```bash
cd ~/sonarqube_pr_analysis
```

Set the SonarQube token without showing it on screen:

```bash
read -s SONAR_TOKEN && export SONAR_TOKEN
```

Paste the token and press Enter.

Check that the token is set:

```bash
test -n "$SONAR_TOKEN" && echo "SONAR_TOKEN is set" || echo "SONAR_TOKEN is missing"
```

## 3. Run the full 64-pair analysis

```bash
cd ~/sonarqube_pr_analysis
python3 run_sonarqube_for_selected_pairs.py \
  --repo ~/ideavim \
  --pairs selected_64_ideavim_pairs.csv \
  --sonar-url http://localhost:9000 \
  --results-dir results_full_64
```

## 4. Check output files

```bash
ls -la ~/sonarqube_pr_analysis/results_full_64
```

Main result file:

```text
~/sonarqube_pr_analysis/results_full_64/sonarqube_pr_level_results.csv
```

Failure/skipped file:

```text
~/sonarqube_pr_analysis/results_full_64/sonarqube_pr_level_failures.csv
```

## 5. Thesis note

The 10-pair run should be described as a pilot that validated the PR-level SonarQube procedure. The full 64-pair run should be used as the main quantitative PR-level SonarQube result.


## Mid Run Analysis

Some matched PRs were excluded from the SonarQube PR-level analysis because their changed files were documentation, configuration, workflow, or other non-source files. These PRs were kept in the matching dataset but skipped in the SonarQube comparison because they did not contain analyzable source code.


### Results
Your final full-64 status is:

Total matched PRs attempted: 128
Successful PR scans: 114
Failed/skipped PR scans: 14
Success rate: 89.1%
Skipped rate: 10.9%

The full PR-level SonarQube analysis was attempted on 128 matched IdeaVim PRs: 64 AI-author PRs and 64 matched human PRs. SonarQube results were obtained for 114 PRs. The remaining 14 PRs were skipped because they did not contain analyzable source files under the selected source-file criteria.


Rows by treatment:
AI: 62
HUMAN: 52

Mean values by treatment:
treatment,bugs,vulnerabilities,security_hotspots,code_smells,duplicated_lines_density,ncloc
AI,0.0,0.0,0.0,5.29,0.518,294.829
HUMAN,0.019,0.0,0.0,2.577,0.216,321.884

Median values by treatment:
treatment,bugs,vulnerabilities,security_hotspots,code_smells,duplicated_lines_density,ncloc
AI,0.0,0.0,0.0,7.0,0.0,141.0
HUMAN,0.0,0.0,0.0,0.5,0.0,181.0

Total issues by treatment:
treatment,bugs,vulnerabilities,security_hotspots,code_smells
AI,0,0,0,328
HUMAN,1,0,0,134


### Key finding

AI PRs had more maintainability issues than matched human PRs:

Mean code smells:
AI: 5.29
Human: 2.58

Median code smells:
AI: 7.0
Human: 0.5

Total code smells:
AI: 328
Human: 134


### Security and reliability finding

There is almost no difference for security/reliability:

AI:
0 bugs
0 vulnerabilities
0 security hotspots

Human:
1 bug
0 vulnerabilities
0 security hotspots

->  The observed difference is mainly in maintainability, not in security or reliability.


The full PR-level SonarQube analysis was attempted on 128 matched IdeaVim PRs. SonarQube results were obtained for 114 PRs: 62 AI-author PRs and 52 matched human PRs. The remaining 14 PRs were skipped because they did not contain analyzable source files. Within the analyzable subset, AI-author PRs had a higher average number of code smells than human PRs (5.29 vs. 2.58), and a higher median number of code smells (7.0 vs. 0.5). Security and reliability issues were almost absent in both groups.

## Final Results

Created:
results_full_64/sonarqube_pr_level_results_with_normalized_smells.csv
results_full_64/sonarqube_normalized_summary.csv

Summary:
{'treatment': 'AI', 'analyzable_prs': 62, 'mean_code_smells': 5.29, 'median_code_smells': 7.0, 'mean_code_smells_per_100_loc': 0.956, 'median_code_smells_per_100_loc': 0.295, 'mean_ncloc': 294.829, 'median_ncloc': 141.0}
{'treatment': 'HUMAN', 'analyzable_prs': 52, 'mean_code_smells': 2.577, 'median_code_smells': 0.5, 'mean_code_smells_per_100_loc': 0.8, 'median_code_smells_per_100_loc': 0.45, 'mean_ncloc': 321.884, 'median_ncloc': 181.0}

Because raw code-smell counts can be affected by the amount of analyzed code, I also normalized maintainability issues by analyzed lines of code. I calculated code smells per 100 lines of code for each analyzable PR. This allowed the SonarQube comparison to distinguish between PRs having more issues simply because they touched more code and PRs having a higher issue density.