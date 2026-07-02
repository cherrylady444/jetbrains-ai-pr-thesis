#!/usr/bin/env python3
"""
Estimate the PR merge-latency model on the enriched 2025-2026 dataset.

Main model:

log_merge_latency_i =
    beta0 + beta1 AI_i
    + beta2 log_patch_size_i
    + beta3 log_num_commits_i
    + beta4 log_contributor_experience_i
    + RepoFE_i + TimeFE_i + eps_i

Expected enriched input columns:
    repo, pr_number, author, created_at, merged_at,
    ai_pr_author, ai_commit_level,
    additions, deletions, patch_size, num_commits

Contributor experience definition used here:
    number of previous merged PRs by the same author in the same repo
    whose merged_at timestamp is strictly before the current PR's created_at.

Normal run from the project root:
    python3 25_26/combined_results/regression/merge_latency_model.py

No input/output flags are needed. If this script is located in:
    25_26/combined_results/regression/merge_latency_model.py

it automatically reads:
    25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv

and writes:
    25_26/combined_results/regression/results/merge_latency_analysis_dataset.csv
    25_26/combined_results/regression/results/merge_latency_model_results.txt
    25_26/combined_results/regression/results/merge_latency_model_results.coef_table.csv
    25_26/combined_results/regression/results/merge_latency_model_results.repo_balance.csv
    25_26/combined_results/regression/results/merge_latency_model_results.descriptives_by_ai.csv

Optional better experience history:
    python3 25_26/combined_results/regression/merge_latency_model.py \
      --experience-history-csv 25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2024_2026_enriched.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


TARGET_REPOS = [
    "ideavim",
    "ktor",
    "koog",
    "ring-ui",
    "Exposed",
    "kotlin-web-site",
    "kotlinconf-app",
    "kotlin",
    "xodus-dnq",
]

REQUIRED_BASE_COLUMNS = {
    "repo",
    "pr_number",
    "author",
    "created_at",
    "merged_at",
    "ai_pr_author",
    "ai_commit_level",
}

REQUIRED_ENRICHED_COLUMNS = {
    "additions",
    "deletions",
    "num_commits",
}


def _default_data_dir() -> Path:
    """
    Use the same folder convention as the enrichment script.

    If this script is placed in:
        combined_results/regression/run_merge_latency_model_edited.py

    then data is expected in:
        combined_results/data_all_repos/

    If the script is run from a flat folder, fall back to the script's own folder.
    """
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "regression":
        return script_dir.parent / "data_all_repos"
    return script_dir


def _default_results_dir() -> Path:
    """Store all outputs under regression/results when available."""
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "regression":
        return script_dir / "results"
    return script_dir / "results"


DATA_DIR = _default_data_dir()
RESULTS_DIR = _default_results_dir()
DEFAULT_INPUT_CSV = DATA_DIR / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
DEFAULT_ANALYSIS_CSV = RESULTS_DIR / "merge_latency_analysis_dataset.csv"
DEFAULT_OUTPUT_TXT = RESULTS_DIR / "merge_latency_model_results.txt"


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return pd.read_csv(path, low_memory=False)


def _coerce_datetime(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", utc=True)
    return df


def _coerce_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _validate_columns(df: pd.DataFrame, required: set[str], label: str) -> None:
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"{label} is missing required columns: {missing}")


def _compute_contributor_experience(
    analysis_df: pd.DataFrame,
    repos: list[str],
    experience_history_csv: Path | None = None,
) -> pd.Series:
    """
    Count previous merged PRs by same author in same repo before current PR creation.

    This uses merged_at, not created_at, because the theoretical variable is prior
    successful merged-PR experience that existed when the current PR was opened.
    """
    if experience_history_csv is None:
        hist = analysis_df[["repo", "author", "created_at", "merged_at"]].copy()
    else:
        hist = _read_csv(experience_history_csv)
        _validate_columns(hist, {"repo", "author", "created_at", "merged_at"}, "Experience history CSV")
        hist = _coerce_datetime(hist, ["created_at", "merged_at"])
        hist = hist[hist["repo"].isin(repos)].copy()

    hist = hist.dropna(subset=["repo", "author", "merged_at"])

    # For each repo-author pair, store sorted historical merge times.
    merge_times_by_author_repo: dict[tuple[str, str], np.ndarray] = {}
    for key, group in hist.groupby(["repo", "author"], sort=False):
        # Convert to int64 nanoseconds for fast and stable searchsorted comparisons.
        times = group["merged_at"].sort_values().astype("int64").to_numpy()
        merge_times_by_author_repo[key] = times

    created_ns = analysis_df["created_at"].astype("int64").to_numpy()
    repo_values = analysis_df["repo"].astype(str).to_numpy()
    author_values = analysis_df["author"].astype(str).to_numpy()

    experience = np.zeros(len(analysis_df), dtype=int)
    for i, (repo, author, created_time) in enumerate(zip(repo_values, author_values, created_ns)):
        times = merge_times_by_author_repo.get((repo, author))
        if times is None:
            experience[i] = 0
        else:
            # side='left' enforces merged_at < current created_at, not <=.
            experience[i] = int(np.searchsorted(times, created_time, side="left"))

    return pd.Series(experience, index=analysis_df.index, name="contributor_experience")


def build_analysis_dataset(
    input_csv: Path,
    output_csv: Path,
    repos: list[str] = TARGET_REPOS,
    experience_history_csv: Path | None = None,
    require_enriched_controls: bool = True,
) -> pd.DataFrame:
    df = _read_csv(input_csv)
    _validate_columns(df, REQUIRED_BASE_COLUMNS, "Input CSV")

    if require_enriched_controls:
        _validate_columns(df, REQUIRED_ENRICHED_COLUMNS, "Input CSV")

    df = _coerce_datetime(df, ["created_at", "merged_at", "closed_at"])
    df = _coerce_numeric(
        df,
        [
            "ai_pr_author",
            "ai_commit_level",
            "ai_assisted",
            "additions",
            "deletions",
            "patch_size",
            "num_commits",
            "changed_files",
            "comments",
            "review_comments",
        ],
    )

    # Keep the thesis target repositories and merged PRs only.
    df = df[df["repo"].isin(repos)].copy()
    df = df.dropna(subset=["created_at", "merged_at", "author", "repo"])

    # Outcome.
    df["merge_latency_hours"] = (
        df["merged_at"] - df["created_at"]
    ).dt.total_seconds() / 3600.0
    df = df[df["merge_latency_hours"] >= 0].copy()
    df["log_merge_latency"] = np.log1p(df["merge_latency_hours"])

    # Treatment: AI if PR author signal OR commit-level signal.
    df["AI"] = (
        (df["ai_pr_author"].fillna(0).astype(int) == 1)
        | (df["ai_commit_level"].fillna(0).astype(int) == 1)
    ).astype(int)

    # Size and commit controls.
    if "patch_size" not in df.columns or df["patch_size"].isna().all():
        df["patch_size"] = df["additions"].fillna(0) + df["deletions"].fillna(0)
    else:
        # Recompute where patch_size is missing but additions/deletions exist.
        missing_patch = df["patch_size"].isna()
        df.loc[missing_patch, "patch_size"] = (
            df.loc[missing_patch, "additions"].fillna(0)
            + df.loc[missing_patch, "deletions"].fillna(0)
        )

    df["log_patch_size"] = np.log1p(df["patch_size"].fillna(0))
    df["log_num_commits"] = np.log1p(df["num_commits"].fillna(0))

    # Contributor experience.
    df["contributor_experience"] = _compute_contributor_experience(
        analysis_df=df,
        repos=repos,
        experience_history_csv=experience_history_csv,
    )
    df["log_contributor_experience"] = np.log1p(df["contributor_experience"])

    # Time fixed effects.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        df["year_month"] = df["created_at"].dt.to_period("M").astype(str)
    df["year"] = df["created_at"].dt.year.astype(str)

    # Useful readable dates.
    df["created_date"] = df["created_at"].dt.date.astype(str)
    df["merged_date"] = df["merged_at"].dt.date.astype(str)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)
    return df


def estimate_model(
    df: pd.DataFrame,
    output_txt: Path,
    time_fe: str = "year_month",
    covariance: str = "HC3",
) -> None:
    controls = [
        "log_patch_size",
        "log_num_commits",
        "log_contributor_experience",
    ]

    model_cols = ["log_merge_latency", "AI", "repo", time_fe] + controls
    model_df = df.dropna(subset=model_cols).copy()

    if model_df.empty:
        raise ValueError("No usable rows remain after dropping missing model variables.")

    # Ensure the model contains variation in AI treatment.
    if model_df["AI"].nunique() < 2:
        raise ValueError("The model sample has no AI/human variation after filtering.")

    formula = (
        "log_merge_latency ~ AI"
        " + log_patch_size"
        " + log_num_commits"
        " + log_contributor_experience"
        " + C(repo)"
        f" + C({time_fe})"
    )

    if covariance == "HC3":
        result = smf.ols(formula=formula, data=model_df).fit(cov_type="HC3")
        covariance_label = "HC3 robust SE"
    elif covariance == "repo_cluster":
        # Use with caution: only 9 repositories, so cluster-robust SEs are fragile.
        result = smf.ols(formula=formula, data=model_df).fit(
            cov_type="cluster",
            cov_kwds={"groups": model_df["repo"]},
        )
        covariance_label = "cluster-robust SE by repo"
    else:
        raise ValueError("covariance must be either 'HC3' or 'repo_cluster'")

    output_txt.parent.mkdir(parents=True, exist_ok=True)

    ai_coef = result.params.get("AI", np.nan)
    ai_ci = result.conf_int().loc["AI"].tolist() if "AI" in result.params else [np.nan, np.nan]
    pct_effect = 100 * (np.exp(ai_coef) - 1)
    pct_low = 100 * (np.exp(ai_ci[0]) - 1)
    pct_high = 100 * (np.exp(ai_ci[1]) - 1)

    repo_balance = (
        model_df.groupby("repo")["AI"]
        .agg(total="count", ai="sum")
        .assign(human=lambda x: x["total"] - x["ai"])
        .sort_values("ai", ascending=False)
    )

    descriptive = model_df.groupby("AI").agg(
        n=("AI", "size"),
        mean_merge_latency_hours=("merge_latency_hours", "mean"),
        median_merge_latency_hours=("merge_latency_hours", "median"),
        mean_patch_size=("patch_size", "mean"),
        median_patch_size=("patch_size", "median"),
        mean_num_commits=("num_commits", "mean"),
        median_num_commits=("num_commits", "median"),
        mean_contributor_experience=("contributor_experience", "mean"),
        median_contributor_experience=("contributor_experience", "median"),
    )

    with open(output_txt, "w", encoding="utf-8") as f:
        f.write("MERGE-LATENCY MODEL\n")
        f.write("===================\n\n")
        f.write(f"Formula:\n{formula}\n\n")
        f.write(f"Rows used: {len(model_df):,}\n")
        f.write(f"Repositories: {model_df['repo'].nunique()}\n")
        f.write(f"Time FE: {time_fe}\n")
        f.write(f"Covariance estimator: {covariance_label}\n\n")
        f.write("AI coefficient interpretation:\n")
        f.write(f"  beta_AI = {ai_coef:.6f}\n")
        f.write(f"  Approximate percent effect = {pct_effect:.2f}%\n")
        f.write(f"  95% CI in percent terms = [{pct_low:.2f}%, {pct_high:.2f}%]\n")
        f.write(f"  p-value = {result.pvalues.get('AI', np.nan):.6g}\n\n")
        f.write("AI/human balance by repository:\n")
        f.write(repo_balance.to_string())
        f.write("\n\nDescriptive statistics by AI status:\n")
        f.write(descriptive.to_string())
        f.write("\n\nFull regression output:\n")
        f.write(str(result.summary()))

    # Also print results to terminal for quick inspection.
    print("\n=== MERGE-LATENCY MODEL RESULTS ===\n")
    print(f"Formula:\n{formula}\n")
    print(f"Rows used: {len(model_df):,}")
    print(f"Repositories: {model_df['repo'].nunique()}")
    print(f"Time FE: {time_fe}")
    print(f"Covariance estimator: {covariance_label}\n")
    print("AI coefficient interpretation:")
    print(f"  beta_AI = {ai_coef:.6f}")
    print(f"  Approximate percent effect = {pct_effect:.2f}%")
    print(f"  95% CI in percent terms = [{pct_low:.2f}%, {pct_high:.2f}%]")
    print(f"  p-value = {result.pvalues.get('AI', np.nan):.6g}\n")
    print("AI/human balance by repository:")
    print(repo_balance.to_string())
    print("\nDescriptive statistics by AI status:")
    print(descriptive.to_string())
    print("\nFull regression output:")
    print(result.summary())

    coef_table = pd.DataFrame({
        "term": result.params.index,
        "coef": result.params.values,
        "std_err": result.bse.values,
        "t": result.tvalues.values,
        "p_value": result.pvalues.values,
    })
    ci = result.conf_int()
    coef_table["ci_low"] = ci[0].values
    coef_table["ci_high"] = ci[1].values
    coef_table.to_csv(output_txt.with_suffix(".coef_table.csv"), index=False)
    repo_balance.to_csv(output_txt.with_suffix(".repo_balance.csv"))
    descriptive.to_csv(output_txt.with_suffix(".descriptives_by_ai.csv"))


def parse_args() -> argparse.Namespace:
    """
    The normal workflow needs no flags:
        python3 25_26/combined_results/regression/merge_latency_model.py

    Input/output paths are fixed by the project folder structure. The remaining
    optional arguments are only for methodological variants, not for normal use.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Estimate the merge-latency regression using the enriched 2025-2026 "
            "dataset from the project data_all_repos folder. No input/output "
            "flags are required for the standard thesis run."
        )
    )
    parser.add_argument(
        "--experience-history-csv",
        type=Path,
        default=None,
        help=(
            "Optional longer merged-PR history file. If omitted, contributor experience "
            "is computed within the enriched 2025-2026 input sample only."
        ),
    )
    parser.add_argument(
        "--time-fe",
        choices=["year_month", "year"],
        default="year_month",
        help="Time fixed-effect granularity. Default: year_month.",
    )
    parser.add_argument(
        "--covariance",
        choices=["HC3", "repo_cluster"],
        default="HC3",
        help="Standard-error estimator. HC3 is recommended with only 9 repos.",
    )
    return parser.parse_args()

def main() -> None:
    args = parse_args()

    input_csv = DEFAULT_INPUT_CSV
    analysis_csv = DEFAULT_ANALYSIS_CSV
    output_txt = DEFAULT_OUTPUT_TXT

    print("Running merge-latency model with project-default paths.")
    print(f"Input CSV: {input_csv}")
    print(f"Analysis CSV: {analysis_csv}")
    print(f"Results TXT: {output_txt}")

    try:
        df = build_analysis_dataset(
            input_csv=input_csv,
            output_csv=analysis_csv,
            experience_history_csv=args.experience_history_csv,
            require_enriched_controls=True,
        )
        estimate_model(
            df=df,
            output_txt=output_txt,
            time_fe=args.time_fe,
            covariance=args.covariance,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

    print(f"Saved analysis dataset: {analysis_csv}")
    print(f"Saved model results: {output_txt}")
    print(f"Saved coefficient table: {output_txt.with_suffix('.coef_table.csv')}")
    print(f"Saved repo balance table: {output_txt.with_suffix('.repo_balance.csv')}")
    print(f"Saved descriptives table: {output_txt.with_suffix('.descriptives_by_ai.csv')}")


if __name__ == "__main__":
    main()
