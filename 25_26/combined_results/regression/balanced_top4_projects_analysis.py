#!/usr/bin/env python3
"""
Balanced top-4 project analysis for PR merge latency, excluding contributor experience.

Purpose
-------
This script implements the extra analysis suggested by the supervisor, but intentionally excludes contributor experience from matching and regressions:

1. Restrict the dataset to the top 4 repositories by number of AI-assisted PRs.
2. Create more balanced AI vs human comparison samples.
3. Compare merge latency between AI-assisted and human PRs.
4. Run simple regression models on the balanced data.

This is NOT meant to replace the main fixed-effects model. It is a robustness / sensitivity
analysis that checks whether the conclusions change when the AI and human groups are made more
comparable.

Recommended location in your project
------------------------------------
Put this file here:

    25_26/combined_results/regression/balanced_top4_projects_analysis_no_contributor_experience.py

Run from the project root with:

    python3 25_26/combined_results/regression/balanced_top4_projects_analysis_no_contributor_experience.py

Expected input
--------------
The script expects the enriched dataset here:

    25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv

Main outputs
------------
The script writes outputs to:

    25_26/combined_results/regression/results/balanced_top4_projects_no_contributor_experience/

Subfolders:

    01_top4_unbalanced/
    02_balanced_1to1_by_repo_random/
    03_matched_1to1_by_repo_nearest/

Dependencies
------------
    pip install pandas numpy statsmodels

Notes on balancing
------------------
The script creates two balanced datasets:

A. 1:1 random balance within repo:
   For each top-4 repository, keep all AI PRs and randomly sample the same number of human PRs.
   This fixes the biggest imbalance in a simple and transparent way.

B. 1:1 nearest-neighbour matching within repo:
   For each AI PR, select one human PR from the same repository that is closest on:
     - year-month timing
     - log patch size
     - log number of commits
   This is a more comparable, but still simple, matched sample.

The matching is greedy and no-replacement. It is intentionally simple and explainable for a thesis.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------

SCRIPT_PATH = Path(__file__).resolve()
BASE_DIR = SCRIPT_PATH.parents[1]  # .../combined_results
DATA_DIR = BASE_DIR / "data_all_repos"
RESULTS_ROOT = BASE_DIR / "regression" / "results" / "balanced_top4_projects_no_contributor_experience"

INPUT_CSV = DATA_DIR / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"

# If you want to force a specific top-4 list, replace None with a list, e.g.:
# FORCED_TOP_REPOS = ["ideavim", "ktor", "koog", "ring-ui"]
FORCED_TOP_REPOS: list[str] | None = None

RANDOM_SEED = 42


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

@dataclass
class ModelResultSummary:
    sample_name: str
    formula: str
    rows: int
    ai_beta: float | None
    ai_p_value: float | None
    ai_pct_effect: float | None
    ai_pct_ci_low: float | None
    ai_pct_ci_high: float | None
    r_squared: float | None


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def pct_from_log_coef(beta: float) -> float:
    """Convert a log-outcome coefficient into an approximate percentage effect."""
    return 100.0 * (np.exp(beta) - 1.0)


def safe_log1p(series: pd.Series) -> pd.Series:
    """Convert to numeric and apply log(1+x), protecting against missing values."""
    values = pd.to_numeric(series, errors="coerce")
    values = values.clip(lower=0)
    return np.log1p(values)


def build_analysis_dataset(input_csv: Path) -> pd.DataFrame:
    """Read the enriched PR dataset and construct all variables needed for the analysis."""
    if not input_csv.exists():
        raise FileNotFoundError(f"Input CSV not found: {input_csv}")

    df = pd.read_csv(input_csv)

    required = {
        "repo",
        "pr_number",
        "author",
        "created_at",
        "merged_at",
        "ai_pr_author",
        "ai_commit_level",
        "additions",
        "deletions",
        "patch_size",
        "num_commits",
    }
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"Input CSV is missing required columns: {missing}")

    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    df["merged_at"] = pd.to_datetime(df["merged_at"], errors="coerce", utc=True)

    # Keep only usable merged PRs.
    df = df.dropna(subset=["repo", "author", "created_at", "merged_at"]).copy()

    # Outcome: merge latency in hours, then logged because latency is heavily skewed.
    df["merge_latency_hours"] = (df["merged_at"] - df["created_at"]).dt.total_seconds() / 3600.0
    df = df[df["merge_latency_hours"] >= 0].copy()
    df["log_merge_latency"] = np.log1p(df["merge_latency_hours"])

    # Main combined AI indicator.
    df["AI"] = (
        (pd.to_numeric(df["ai_pr_author"], errors="coerce").fillna(0).astype(int) == 1)
        | (pd.to_numeric(df["ai_commit_level"], errors="coerce").fillna(0).astype(int) == 1)
    ).astype(int)

    # Complexity controls.
    # If patch_size already exists, use it. Otherwise reconstruct it from additions + deletions.
    df["patch_size"] = pd.to_numeric(df["patch_size"], errors="coerce")
    missing_patch = df["patch_size"].isna()
    if missing_patch.any():
        additions = pd.to_numeric(df["additions"], errors="coerce").fillna(0)
        deletions = pd.to_numeric(df["deletions"], errors="coerce").fillna(0)
        df.loc[missing_patch, "patch_size"] = additions[missing_patch] + deletions[missing_patch]

    df["log_patch_size"] = safe_log1p(df["patch_size"])
    df["log_num_commits"] = safe_log1p(df["num_commits"])

    if "changed_files" in df.columns:
        df["log_changed_files"] = safe_log1p(df["changed_files"])

    # Contributor experience is intentionally NOT computed or used in this version.
    # This script is designed to test the top-4 balanced analysis without contributor experience.

    # Time variables.
    df["year_month"] = df["created_at"].dt.to_period("M").astype(str)
    df["year"] = df["created_at"].dt.year.astype(str)
    df["month_index"] = df["created_at"].dt.year * 12 + df["created_at"].dt.month

    return df


def choose_top_repos(df: pd.DataFrame, n: int = 4) -> list[str]:
    """Choose the top N repositories by number of AI-assisted PRs."""
    if FORCED_TOP_REPOS is not None:
        return FORCED_TOP_REPOS

    balance = (
        df.groupby("repo")["AI"]
        .agg(total="count", ai="sum")
        .assign(human=lambda x: x["total"] - x["ai"])
        .sort_values(["ai", "total"], ascending=False)
    )
    return balance.head(n).index.tolist()


def repo_balance_table(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("repo")["AI"]
        .agg(total="count", ai="sum")
        .assign(human=lambda x: x["total"] - x["ai"])
        .sort_values("ai", ascending=False)
    )


def descriptives_by_ai(df: pd.DataFrame) -> pd.DataFrame:
    cols = {
        "merge_latency_hours": ["mean", "median"],
        "patch_size": ["mean", "median"],
        "num_commits": ["mean", "median"],
    }
    if "changed_files" in df.columns:
        cols["changed_files"] = ["mean", "median"]

    desc = df.groupby("AI").agg(cols)
    desc.columns = [f"{stat}_{var}" for var, stat in desc.columns]
    desc.insert(0, "n", df.groupby("AI").size())
    return desc


def simple_difference_table(df: pd.DataFrame) -> pd.DataFrame:
    """Simple AI-human differences in raw and logged merge latency."""
    human = df[df["AI"] == 0]
    ai = df[df["AI"] == 1]

    def mean_or_nan(x: pd.Series) -> float:
        return float(x.mean()) if len(x) else np.nan

    rows = []
    for var in ["merge_latency_hours", "log_merge_latency"]:
        ai_mean = mean_or_nan(ai[var])
        human_mean = mean_or_nan(human[var])
        diff = ai_mean - human_mean
        pct = pct_from_log_coef(diff) if var == "log_merge_latency" else np.nan
        rows.append({
            "variable": var,
            "human_mean": human_mean,
            "ai_mean": ai_mean,
            "ai_minus_human": diff,
            "percent_effect_if_logged": pct,
            "human_n": len(human),
            "ai_n": len(ai),
        })
    return pd.DataFrame(rows)


def make_balanced_1to1_by_repo_random(df: pd.DataFrame, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """
    Keep all AI PRs and randomly sample the same number of human PRs within each repo.

    Example:
      repo A has 30 AI and 500 human PRs -> keep 30 AI and random 30 human.
    """
    rng = np.random.default_rng(seed)
    parts = []

    for repo, group in df.groupby("repo", sort=False):
        ai = group[group["AI"] == 1]
        human = group[group["AI"] == 0]
        n = min(len(ai), len(human))
        if n == 0:
            continue

        sampled_human_idx = rng.choice(human.index.to_numpy(), size=n, replace=False)
        sampled_ai_idx = rng.choice(ai.index.to_numpy(), size=n, replace=False)
        parts.append(group.loc[np.concatenate([sampled_ai_idx, sampled_human_idx])])

    if not parts:
        raise ValueError("Could not create balanced sample: no repo has both AI and human PRs.")

    balanced = pd.concat(parts, axis=0).sort_values(["repo", "created_at", "AI"]).copy()
    balanced["balance_method"] = "1to1_by_repo_random"
    return balanced


def _standardize_for_matching(ai: pd.DataFrame, human: pd.DataFrame, cols: Iterable[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Standardize matching columns using pooled mean/std within a repository."""
    ai_z = ai.copy()
    human_z = human.copy()
    pooled = pd.concat([ai[list(cols)], human[list(cols)]], axis=0)

    for col in cols:
        mean = pooled[col].mean()
        std = pooled[col].std(ddof=0)
        if not np.isfinite(std) or std == 0:
            std = 1.0
        ai_z[f"_z_{col}"] = (ai_z[col] - mean) / std
        human_z[f"_z_{col}"] = (human_z[col] - mean) / std

    return ai_z, human_z


def make_matched_1to1_by_repo_nearest(df: pd.DataFrame) -> pd.DataFrame:
    """
    Greedy 1:1 nearest-neighbour matching within repo, without replacement.

    For each AI PR, choose the unused human PR in the same repo with the smallest distance on:
      - month_index
      - log_patch_size
      - log_num_commits
      - log_contributor_experience

    This keeps the matching simple, transparent, and easy to explain.
    """
    match_cols = [
        "month_index",
        "log_patch_size",
        "log_num_commits",
    ]

    needed = ["repo", "AI", "created_at"] + match_cols
    match_df = df.dropna(subset=needed).copy()

    matched_parts = []
    match_rows = []

    for repo, group in match_df.groupby("repo", sort=False):
        ai = group[group["AI"] == 1].sort_values("created_at").copy()
        human = group[group["AI"] == 0].copy()

        if len(ai) == 0 or len(human) == 0:
            continue

        # If there are more AI PRs than human PRs, match only the feasible number.
        ai = ai.head(min(len(ai), len(human))).copy()
        ai_z, human_z = _standardize_for_matching(ai, human, match_cols)

        available_human_indices = set(human_z.index.tolist())
        zcols = [f"_z_{c}" for c in match_cols]

        for ai_idx, ai_row in ai_z.iterrows():
            if not available_human_indices:
                break

            candidates = human_z.loc[list(available_human_indices)]
            diffs = candidates[zcols].to_numpy() - ai_row[zcols].to_numpy(dtype=float)
            distances = np.sqrt(np.sum(diffs ** 2, axis=1))
            best_position = int(np.argmin(distances))
            best_human_idx = candidates.index[best_position]
            best_distance = float(distances[best_position])

            available_human_indices.remove(best_human_idx)

            matched_parts.append(group.loc[[ai_idx, best_human_idx]])
            match_rows.append({
                "repo": repo,
                "ai_pr_number": group.loc[ai_idx, "pr_number"],
                "human_pr_number": group.loc[best_human_idx, "pr_number"],
                "distance": best_distance,
                "ai_created_at": group.loc[ai_idx, "created_at"],
                "human_created_at": group.loc[best_human_idx, "created_at"],
                "ai_patch_size": group.loc[ai_idx, "patch_size"],
                "human_patch_size": group.loc[best_human_idx, "patch_size"],
                "ai_num_commits": group.loc[ai_idx, "num_commits"],
                "human_num_commits": group.loc[best_human_idx, "num_commits"],
            })

    if not matched_parts:
        raise ValueError("Could not create nearest-neighbour matched sample.")

    matched = pd.concat(matched_parts, axis=0).sort_values(["repo", "created_at", "AI"]).copy()
    matched["balance_method"] = "1to1_by_repo_nearest"
    match_table = pd.DataFrame(match_rows)
    return matched, match_table


def fit_and_save_models(df: pd.DataFrame, out_dir: Path, sample_name: str) -> list[ModelResultSummary]:
    """Run simple and adjusted OLS models and save text + coefficient tables."""
    ensure_dir(out_dir)

    model_specs = {
        # Simple comparison: this is the clearest answer to "are AI PRs slower in this sample?"
        "model_1_simple_ai_only": "log_merge_latency ~ AI",

        # Adjust for core PR-level confounders but avoid many fixed effects.
        "model_2_adjusted_controls": (
            "log_merge_latency ~ AI + log_patch_size + log_num_commits"
        ),

        # Add repo fixed effects. Since balancing is already done within top repos, this is still stable.
        "model_3_adjusted_repo_fe": (
            "log_merge_latency ~ AI + log_patch_size + log_num_commits + C(repo)"
        ),

        # Add year fixed effects, not year-month. Month FE may be too granular for a small balanced sample.
        "model_4_adjusted_repo_year_fe": (
            "log_merge_latency ~ AI + log_patch_size + log_num_commits + C(repo) + C(year)"
        ),
    }

    summaries: list[ModelResultSummary] = []

    for model_name, formula in model_specs.items():
        needed_cols = ["log_merge_latency", "AI", "log_patch_size", "log_num_commits", "repo", "year"]
        model_df = df.dropna(subset=[c for c in needed_cols if c in df.columns]).copy()

        if model_df["AI"].nunique() < 2:
            warnings.warn(f"Skipping {model_name}: AI has fewer than two levels.")
            continue

        fit = smf.ols(formula=formula, data=model_df).fit(cov_type="HC3")

        coef_table = pd.DataFrame({
            "term": fit.params.index,
            "coef": fit.params.values,
            "std_err": fit.bse.values,
            "z_or_t": fit.tvalues.values,
            "p_value": fit.pvalues.values,
        })
        ci = fit.conf_int()
        coef_table["ci_low"] = ci[0].values
        coef_table["ci_high"] = ci[1].values
        coef_table["percent_effect"] = np.where(
            coef_table["term"].eq("AI"),
            coef_table["coef"].map(pct_from_log_coef),
            np.nan,
        )
        coef_table.to_csv(out_dir / f"{model_name}.coef_table.csv", index=False)

        ai_beta = fit.params.get("AI", np.nan)
        ai_p = fit.pvalues.get("AI", np.nan)
        if "AI" in fit.params.index:
            ai_ci = fit.conf_int().loc["AI"]
            ai_pct = pct_from_log_coef(ai_beta)
            ai_pct_low = pct_from_log_coef(ai_ci[0])
            ai_pct_high = pct_from_log_coef(ai_ci[1])
        else:
            ai_pct = ai_pct_low = ai_pct_high = np.nan

        with open(out_dir / f"{model_name}.txt", "w", encoding="utf-8") as f:
            f.write(f"{sample_name}\n")
            f.write("=" * len(sample_name) + "\n\n")
            f.write(f"Model: {model_name}\n")
            f.write(f"Formula:\n{formula}\n\n")
            f.write(f"Rows used: {len(model_df):,}\n")
            f.write("Covariance estimator: HC3 robust standard errors\n\n")
            f.write("AI coefficient interpretation:\n")
            f.write(f"  beta_AI = {ai_beta:.6f}\n")
            f.write(f"  approximate percent effect = {ai_pct:.2f}%\n")
            f.write(f"  95% CI in percent terms = [{ai_pct_low:.2f}%, {ai_pct_high:.2f}%]\n")
            f.write(f"  p-value = {ai_p:.6g}\n\n")
            f.write(str(fit.summary()))
            f.write("\n")

        summaries.append(ModelResultSummary(
            sample_name=sample_name,
            formula=formula,
            rows=len(model_df),
            ai_beta=float(ai_beta),
            ai_p_value=float(ai_p),
            ai_pct_effect=float(ai_pct),
            ai_pct_ci_low=float(ai_pct_low),
            ai_pct_ci_high=float(ai_pct_high),
            r_squared=float(fit.rsquared),
        ))

    return summaries


def save_sample_outputs(df: pd.DataFrame, out_dir: Path, sample_name: str) -> list[ModelResultSummary]:
    """Save data, descriptive tables, and model outputs for one sample."""
    ensure_dir(out_dir)

    df.to_csv(out_dir / "analysis_dataset.csv", index=False)
    repo_balance_table(df).to_csv(out_dir / "repo_balance.csv")
    descriptives_by_ai(df).to_csv(out_dir / "descriptives_by_ai.csv")
    simple_difference_table(df).to_csv(out_dir / "simple_ai_human_differences.csv", index=False)

    return fit_and_save_models(df, out_dir, sample_name)


def write_master_summary(
    top4_repos: list[str],
    summaries: list[ModelResultSummary],
    out_path: Path,
    top4_balance: pd.DataFrame,
) -> None:
    """Write one human-readable summary file across all samples and models."""
    rows = []
    for s in summaries:
        rows.append({
            "sample": s.sample_name,
            "rows": s.rows,
            "formula": s.formula,
            "ai_beta": s.ai_beta,
            "ai_percent_effect": s.ai_pct_effect,
            "ai_percent_ci_low": s.ai_pct_ci_low,
            "ai_percent_ci_high": s.ai_pct_ci_high,
            "ai_p_value": s.ai_p_value,
            "r_squared": s.r_squared,
        })
    summary_df = pd.DataFrame(rows)
    summary_df.to_csv(out_path.with_suffix(".csv"), index=False)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("BALANCED TOP-4 PROJECTS ANALYSIS\n")
        f.write("================================\n\n")
        f.write("Purpose:\n")
        f.write(
            "This analysis checks whether the merge-latency results change when focusing on the "
            "repositories with the most AI-assisted PRs and when using more balanced AI/human samples.\n\n"
        )
        f.write("Top repositories selected by AI PR count:\n")
        for repo in top4_repos:
            f.write(f"  - {repo}\n")
        f.write("\n")
        f.write("AI/human balance in the top-4 unbalanced data:\n")
        f.write("\n")
        f.write(top4_balance.to_string())
        f.write("\n\n")
        f.write("Model summary table:\n")
        f.write("\n")
        if not summary_df.empty:
            display_cols = [
                "sample", "rows", "ai_percent_effect", "ai_percent_ci_low",
                "ai_percent_ci_high", "ai_p_value", "r_squared"
            ]
            f.write(summary_df[display_cols].to_string(index=False))
        f.write("\n\n")
        f.write("How to interpret this file:\n")
        f.write(
            "If the AI coefficient remains similar across the unbalanced top-4 sample, the random balanced "
            "sample, and the nearest-neighbour matched sample, the conclusion is more robust. If it changes "
            "substantially, then the AI result is sensitive to project selection and data balance.\n"
        )


def main() -> None:
    print("Running balanced top-4 projects analysis WITHOUT contributor experience")
    print(f"Input CSV: {INPUT_CSV}")
    print(f"Results folder: {RESULTS_ROOT}")

    ensure_dir(RESULTS_ROOT)

    df = build_analysis_dataset(INPUT_CSV)
    top4_repos = choose_top_repos(df, n=4)
    top4 = df[df["repo"].isin(top4_repos)].copy()

    print(f"Top 4 repositories by AI PR count: {top4_repos}")
    print("Top-4 AI/human balance:")
    print(repo_balance_table(top4))

    all_summaries: list[ModelResultSummary] = []

    # 1. Top-4 unbalanced sample.
    all_summaries.extend(save_sample_outputs(
        top4,
        RESULTS_ROOT / "01_top4_unbalanced",
        "01_top4_unbalanced",
    ))

    # 2. Simple 1:1 balanced random sample within repo.
    balanced_random = make_balanced_1to1_by_repo_random(top4, seed=RANDOM_SEED)
    all_summaries.extend(save_sample_outputs(
        balanced_random,
        RESULTS_ROOT / "02_balanced_1to1_by_repo_random",
        "02_balanced_1to1_by_repo_random",
    ))

    # 3. Nearest-neighbour matched sample within repo.
    matched_nearest, match_table = make_matched_1to1_by_repo_nearest(top4)
    match_dir = RESULTS_ROOT / "03_matched_1to1_by_repo_nearest"
    ensure_dir(match_dir)
    match_table.to_csv(match_dir / "matched_pairs.csv", index=False)
    all_summaries.extend(save_sample_outputs(
        matched_nearest,
        match_dir,
        "03_matched_1to1_by_repo_nearest",
    ))

    # Master summary.
    write_master_summary(
        top4_repos=top4_repos,
        summaries=all_summaries,
        out_path=RESULTS_ROOT / "balanced_top4_projects_summary.txt",
        top4_balance=repo_balance_table(top4),
    )

    print("\nDone.")
    print(f"Saved summary: {RESULTS_ROOT / 'balanced_top4_projects_summary.txt'}")
    print(f"Saved summary CSV: {RESULTS_ROOT / 'balanced_top4_projects_summary.csv'}")
    print("Subfolders:")
    print(f"  {RESULTS_ROOT / '01_top4_unbalanced'}")
    print(f"  {RESULTS_ROOT / '02_balanced_1to1_by_repo_random'}")
    print(f"  {RESULTS_ROOT / '03_matched_1to1_by_repo_nearest'}")


if __name__ == "__main__":
    main()
