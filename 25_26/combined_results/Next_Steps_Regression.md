##### AI AUTHOR + COMMITS (author + co-author) CRITERIA PRS merged (including and very important squashed prs!):

### === SUMMARY ===

	             repo  total\_prs  ai\_pr\_author  ai\_commit  ai\_assisted ai\_assisted\_pct
	          Exposed        736             1          9            9             1.22
	      Grammar-Kit         35             0          4            4            11.43
	              MPS          2             0          0            0             0.00
	            amper         12             0          0            0             0.00
	compose-hot-reload        226             0          0            0             0.00
	          ideavim        607            64         78           78            12.85
	intellij-community          5             0          0            0             0.00
	   intellij-scala          9             0          1            1            11.11
	             koog       1245             1         35           35             2.81
	           kotlin        357             0          7            7             1.96
	  kotlin-web-site       1408             0          9            9             0.64
	   kotlinconf-app        406             4          6            7             1.72
	             ktor       1303             2         41           41             3.15
	        lets-plot        209             0          1            1             0.48
	 lets-plot-kotlin         42             0          3            3             7.14
	         lincheck        439             2          2            2             0.46
	          ring-ui       2162             0         22           22             1.02
	            skiko        230             0          1            1             0.43
	        xodus-dnq        102             0          5            5             4.90

Saved summary to /mnt/d/Ana/UNI/3rdYear/Thesis/Code/V6/thesis\_ai\_scripts/combined\_V2/data\_all\_repos/all\_repos\_ai\_assisted\_summary\_2024\_2026.csv

✓ All done.

**-------------------------------------------------------------------------------------------------------------------------------**

## 2\. For full multivariate regression: enough, but be careful

For the main analysis, I would use repositories with at least 5 AI-assisted PRs, preferably at least 7–10:
- ideavim: 78
- ktor: 41
- koog: 35
- ring-ui: 22
- Exposed: 9
- kotlin-web-site: 9
- kotlinconf-app: 7
- kotlin: 7
- xodus-dnq: 5

= 213 AI-assisted PRs out of 225, meaning you keep almost all useful AI data while removing very weak repositories.

You already have:
- repo
- author
- created\_at
- merged\_at
- pr\_number
- commit evidence

You still need to add:
- additions
- deletions
- changed\_files
- num\_commits
- review\_comments
- issue\_comments
- first\_review\_time
- reviewer list
- contributor prior merged PR count
- reviewer experience / reviewer prior reviews

At minimum, before modelling, add these columns:
- merge\_latency\_hours
- log\_merge\_latency
- patch\_size = additions + deletions
- changed\_files
- num\_commits
- author\_prior\_merged\_prs
- created\_year\_month
- repo\_fixed\_effect

**-----------------------------------------------------------**

**ALSO!!!**

The second biggest issue: 2024 has zero AI PRs

Your data shows:
---
	Year  Total\_PRs  AI\_PRs  AI%
	2024 		3237		0  0.00%
	2025 		4270 	   78  1.83%
	2026		2028 	  147  7.25%

\-> I will keep 2025 to 2026

**-----------------------------------------------------------**

### What I am thinking:

#### **Recommended main model**

```text
log_merge_latency_i =
β0 + β1AI_i
+ β2log_patch_size_i
+ β3log_num_commits_i
+ β4log_contributor_experience_i
+ RepoFE_i
+ TimeFE_i
+ ε_i
```

**Definitions / construction**

```text
merge_latency_hours = merged_at - created_at
log_merge_latency = log(merge_latency_hours + 1)

AI_i = 1 if ai_pr_author = 1 OR ai_commit_level = 1
AI_i = 0 otherwise

patch_size = additions + deletions
log_patch_size = log(patch_size + 1)
-> Larger PRs usually take longer to review.

log_num_commits = log(num_commits + 1)

contributor_experience =
nr of previous merged PRs by same author in same repo
log_contributor_experience = log(contributor_experience + 1)
```
#####  *Repository fixed effects -> RepoFE_i*
```
Some repositories naturally merge PRs faster than others.
Maybe:
  - ideavim merges small PRs very fast
  - ktor has stricter review
  - ring-ui has many UI changes
  - kotlin has slower, more careful review
If you do not control for repository, your model may confuse repository differences with AI effects.
```

##### *Time fixed effects*

```text
TimeFE_i = year-month or year fixed effects
-> Important because AI-assisted PRs mostly appear in 2025–2026, not evenly across the whole period.
```


**-------------------------------------------------------------------------------------------------------------------------------**

##### 3.For error density: not yet enough

You have two realistic options:

*Option A — keep error density, but simplify it.*

Run static analysis on selected repositories only, not all 19. For example:
- ideavim
- ktor
- koog
- ring-ui
- Exposed
- kotlin
- kotlinconf-app
- kotlin-web-site
- xodus-dnq

This is feasible and aligned with your actual AI sample.

*Option B — downgrade error density to a secondary or exploratory metric.*

Your main thesis can be:
	AI-assisted PRs and review process outcomes:
	merge latency, review comments, revision cycles, and post-merge adjustment.

Then SonarQube becomes a robustness/quality subsection, not the whole thesis bottleneck.

Given your time, I would choose Option B unless your supervisor strongly expects SonarQube.

###### 



















