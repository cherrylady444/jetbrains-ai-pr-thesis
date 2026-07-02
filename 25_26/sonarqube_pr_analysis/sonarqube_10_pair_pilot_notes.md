# SonarQube PR-Level Pilot Notes — IdeaVim

## Purpose

This pilot was used to test whether SonarQube can be applied to matched AI-author and human PRs in IdeaVim.

The current repository-level SonarQube scan was treated as a baseline only. The PR-level pilot connects code-quality analysis to the AI-vs-human matched PR comparison.

## Baseline Repository Scan

A full current-state SonarQube scan of IdeaVim was completed first to validate the analysis setup.

Baseline result:

- Repository: `ideavim`
- Lines of code: `68k`
- Security issues: `0`
- Reliability issues: `8`
- Maintainability issues: `822`
- Duplications: `0.5%`
- Quality Gate: `Passed`

Java files were excluded from the baseline scan because SonarQube required compiled Java binaries, while the full IdeaVim build did not complete successfully in the analysis environment.

## Why a Pilot Was Needed

The 10-pair pilot was used to validate the method before scaling to all matched PRs.

It confirmed that:

- historical PRs can be checked out automatically;
- the Gradle `sonar` task is not reliable for older PR states;
- the standalone Docker SonarScanner is more suitable for historical PR analysis;
- some PRs may not contain analyzable source files under the selected criteria;
- the script can produce PR-level SonarQube metrics for matched AI and human PRs.

## Pilot Dataset

The pilot used 10 manually selected IdeaVim matched pairs:

- 5 closest nearest-neighbour matched pairs;
- 5 pairs where the AI PR had much higher merge latency than the matched human PR.

This gave 20 PRs in total:

- 10 AI-author PRs;
- 10 matched human PRs.

## Pilot Execution Result

The script was run on the server using Docker SonarScanner.

Outcome:

- Successful PR scans: `18`
- Failed/skipped PR scans: `2`

The two skipped PRs were:

| Pair group | Pair ID | Treatment | PR | Matched PR | Reason |
|---|---:|---|---:|---:|---|
| ai_slower | 6 | HUMAN | 1561 | 1363 | No analyzable source files found |
| ai_slower | 9 | HUMAN | 1269 | 1360 | No analyzable source files found |

These failures do not indicate SonarQube errors. They mean that the PRs did not contain files that could be analyzed under the current source-file selection rules.

AI PRs:
#1595  code smells = 6
#1782  code smells = 8
#1743  code smells = 0
#1369  code smells = 0
#1701  code smells = 8
#1363  code smells = 1
#1371  code smells = 1
#1620  code smells = 8
#1360  code smells = 0
#1387  code smells = 1

Human PRs:
#1624  code smells = 0
#1657  code smells = 2
#1645  code smells = 1
#1299  code smells = 0
#1664  code smells = 0
#1564  code smells = 1
#1631  code smells = 2
#1577  code smells = 38

In this small PR-level SonarQube pilot, AI-authored PRs did not show security or reliability problems. Maintainability issues appeared in both AI and human PRs. The largest maintainability outlier was a human PR, not an AI PR.

## Initial Pilot Observation

Across the 18 successful scans:

- No PR showed SonarQube bugs.
- No PR showed vulnerabilities.
- No PR showed security hotspots.
- Maintainability issues appeared in both AI and human PRs.
- The largest maintainability outlier in the pilot was a human PR, not an AI PR.

This means the pilot does not support a simple claim that AI-author PRs are worse in code quality. The result is more nuanced.

## Important Method Note

The result column originally named `analyzed_kotlin_files` was renamed to:

```text
analyzed_source_files
```

This is more accurate because the analyzed file list can include Kotlin files, Kotlin build files, and Java-path files. Java files are still excluded from SonarQube analysis using:

```text
-Dsonar.exclusions=**/*.java
```

## Next Step

The 10-pair pilot should be reported as a method-validation step, not as the final quantitative result.

The next step is to run the same PR-level SonarQube script on the full IdeaVim matched dataset:

- 64 AI-author PRs;
- 64 nearest-neighbour matched human PRs.

The full 64-pair analysis should become the main quantitative SonarQube result. The 10-pair pilot can be used to explain the method and provide qualitative examples.

## Suggested Thesis Wording

Before running the full matched-pair SonarQube analysis, I tested the procedure on 10 manually selected IdeaVim matched pairs. This pilot confirmed that historical PRs could be checked out and analyzed using the standalone Docker SonarScanner. Out of 20 PRs, 18 were analyzable, while 2 matched human PRs were skipped because they did not contain analyzable source files under the selected criteria. The pilot showed no security or reliability issues in either AI or human PRs, while maintainability issues appeared in both groups. Therefore, the pilot was used as a method-validation step before scaling the analysis to the full set of 64 matched IdeaVim pairs.
