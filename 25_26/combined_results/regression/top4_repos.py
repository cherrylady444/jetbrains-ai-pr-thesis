#!/usr/bin/env python3
"""
Estimate the PR merge-latency model on the top 4 repositories by AI usage.

This is the top-4 version of merge_latency_model.py.

Main model:

log_merge_latency_i =
    beta0 + beta1 AI_i
    + beta2 log_patch_size_i
    + beta3 log_num_commits_i
    + beta4 log_contributor_experience_i
    + RepoFE_i + TimeFE_i + eps_i

AI definition:

    AI = 1 if ai_pr_author == 1 OR ai_commit_level == 1

Top 4 repositories:

    Automatically selected based on the largest number of AI PRs.

Expected enriched input columns:

    repo, pr_number, author, created_at, merged_at,
    ai_pr_author, ai_commit_level,
    additions, deletions, patch_size, num_commits

Normal run:

    python3 25_26/combined_results/regression/top4_repos.py

Expected folder structure:

    combined_results/
        data_all_repos/
            all_repos_ai_assisted_prs_2025_2026_enriched.csv
        regression/
            merge_latency_model_top4.py
            results/

Outputs:

    regression/results/top4_merge_latency_analysis_dataset.csv
    regression/results/top4_merge_latency_model_results.txt
    regression/results/top4_merge_latency_model_results.coef_table.csv
    regression/results/top4_merge_latency_model_results.repo_balance.csv
    regression/results/top4_merge_latency_model_results.descriptives_by_ai.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


TOP_N_REPOS = 4

CANDIDATE_REPOS = [
    "ideavim",
    "ktor",
    "koog",
    "ring-ui",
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
    script_dir = Path(__file__).resolve().parent

    if script_dir.name == "regression":
        return script_dir.parent / "data_all_repos"

    return script_dir


def _default_results_dir() -> Path:
    script_dir = Path(__file__).resolve().parent

    if script_dir.name == "regression":
        return script_dir / "results"

    return script_dir / "results"


DATA_DIR = _default_data_dir()
RESULTS_DIR = _default_results_dir()

DEFAULT_INPUT_CSV = DATA_DIR / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
DEFAULT_ANALYSIS_CSV = RESULTS_DIR / "top4_merge_latency_analysis_dataset.csv"
DEFAULT_OUTPUT_TXT = RESULTS_DIR / "top4_merge_latency_model_results.txt"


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


def _select_top_ai_repos(df: pd.DataFrame, candidate_repos: list[str], top_n: int) -> list[str]:
    """
    Select the top N repositories by number of AI PRs.

    AI is defined as:
        ai_pr_author == 1 OR ai_commit_level == 1
    """
    temp = df[df["repo"].isin(candidate_repos)].copy()

    temp["AI"] = (
        (temp["ai_pr_author"].fillna(0).astype(int) == 1)
        | (temp["ai_commit_level"].fillna(0).astype(int) == 1)
    ).astype(int)

    repo_ai_counts = (
        temp.groupby("repo")["AI"]
        .sum()
        .sort_values(ascending=False)
    )

    top_repos = repo_ai_counts.head(top_n).index.tolist()

    if len(top_repos) < top_n:
        raise ValueError(
            f"Only found {len(top_repos)} repositories, but requested top {top_n}."
        )

    return top_repos


def _compute_contributor_experience(
    analysis_df: pd.DataFrame,
    repos: list[str],
    experience_history_csv: Path | None = None,
) -> pd.Series:
    """
    Count previous merged PRs by same author in same repo before current PR creation.

    This uses merged_at, not created_at, because the variable represents prior
    successful merged-PR experience that existed when the current PR was opened.
    """
    if experience_history_csv is None:
        hist = analysis_df[["repo", "author", "created_at", "merged_at"]].copy()
    else:
        hist = _read_csv(experience_history_csv)
        _validate_columns(
            hist,
            {"repo", "author", "created_at", "merged_at"},
            "Experience history CSV",
        )
        hist = _coerce_datetime(hist, ["created_at", "merged_at"])
        hist = hist[hist["repo"].isin(repos)].copy()

    hist = hist.dropna(subset=["repo", "author", "merged_at"])

    merge_times_by_author_repo: dict[tuple[str, str], np.ndarray] = {}

    for key, group in hist.groupby(["repo", "author"], sort=False):
        times = group["merged_at"].sort_values().astype("int64").to_numpy()
        merge_times_by_author_repo[key] = times

    created_ns = analysis_df["created_at"].astype("int64").to_numpy()
    repo_values = analysis_df["repo"].astype(str).to_numpy()
    author_values = analysis_df["author"].astype(str).to_numpy()

    experience = np.zeros(len(analysis_df), dtype=int)

    for i, (repo, author, created_time) in enumerate(
        zip(repo_values, author_values, created_ns)
    ):
        times = merge_times_by_author_repo.get((repo, author))

        if times is None:
            experience[i] = 0
        else:
            experience[i] = int(np.searchsorted(times, created_time, side="left"))

    return pd.Series(
        experience,
        index=analysis_df.index,
        name="contributor_experience",
    )


def build_analysis_dataset(
    input_csv: Path,
    output_csv: Path,
    candidate_repos: list[str] = CANDIDATE_REPOS,
    top_n_repos: int = TOP_N_REPOS,
    experience_history_csv: Path | None = None,
    require_enriched_controls: bool = True,
) -> tuple[pd.DataFrame, list[str]]:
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

    # Keep only candidate thesis repositories before selecting the top 4.
    df = df[df["repo"].isin(candidate_repos)].copy()

    # Keep usable merged PRs only.
    df = df.dropna(subset=["created_at", "merged_at", "author", "repo"]).copy()

    # Select top 4 repositories by AI usage.
    top_repos = _select_top_ai_repos(
        df=df,
        candidate_repos=candidate_repos,
        top_n=top_n_repos,
    )

    df = df[df["repo"].isin(top_repos)].copy()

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
        repos=top_repos,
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

    return df, top_repos


def estimate_model(
    df: pd.DataFrame,
    output_txt: Path,
    top_repos: list[str],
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
        result = smf.ols(formula=formula, data=model_df).fit(
            cov_type="cluster",
            cov_kwds={"groups": model_df["repo"]},
        )
        covariance_label = "cluster-robust SE by repo"
    else:
        raise ValueError("covariance must be either 'HC3' or 'repo_cluster'")

    output_txt.parent.mkdir(parents=True, exist_ok=True)

    ai_coef = result.params.get("AI", np.nan)

    if "AI" in result.params:
        ai_ci = result.conf_int().loc["AI"].tolist()
    else:
        ai_ci = [np.nan, np.nan]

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

    report_lines = []

    report_lines.append("TOP 4 AI-USAGE REPOSITORIES MERGE-LATENCY MODEL")
    report_lines.append("================================================")
    report_lines.append("")
    report_lines.append("Repositories included:")

    for repo in top_repos:
        report_lines.append(f"  - {repo}")

    report_lines.append("")
    report_lines.append("Formula:")
    report_lines.append(formula)
    report_lines.append("")
    report_lines.append(f"Rows used: {len(model_df):,}")
    report_lines.append(f"Repositories: {model_df['repo'].nunique()}")
    report_lines.append(f"Time FE: {time_fe}")
    report_lines.append(f"Covariance estimator: {covariance_label}")
    report_lines.append("")
    report_lines.append("AI coefficient interpretation:")
    report_lines.append(f"  beta_AI = {ai_coef:.6f}")
    report_lines.append(f"  Approximate percent effect = {pct_effect:.2f}%")
    report_lines.append(f"  95% CI in percent terms = [{pct_low:.2f}%, {pct_high:.2f}%]")
    report_lines.append(f"  p-value = {result.pvalues.get('AI', np.nan):.6g}")
    report_lines.append("")
    report_lines.append("AI/human balance by repository:")
    report_lines.append(repo_balance.to_string())
    report_lines.append("")
    report_lines.append("Descriptive statistics by AI status:")
    report_lines.append(descriptive.to_string())
    report_lines.append("")
    report_lines.append("Full regression output:")
    report_lines.append(str(result.summary()))

    output_txt.write_text("\n".join(report_lines), encoding="utf-8")

    print("\n=== TOP 4 AI-USAGE REPOSITORIES MERGE-LATENCY MODEL RESULTS ===\n")
    print(f"Repositories included: {', '.join(top_repos)}")
    print(f"\nFormula:\n{formula}\n")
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

    coef_table = pd.DataFrame(
        {
            "term": result.params.index,
            "coef": result.params.values,
            "std_err": result.bse.values,
            "t": result.tvalues.values,
            "p_value": result.pvalues.values,
        }
    )

    ci = result.conf_int()
    coef_table["ci_low"] = ci[0].values
    coef_table["ci_high"] = ci[1].values

    coef_table.to_csv(output_txt.with_suffix(".coef_table.csv"), index=False)
    repo_balance.to_csv(output_txt.with_suffix(".repo_balance.csv"))
    descriptive.to_csv(output_txt.with_suffix(".descriptives_by_ai.csv"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Estimate the top-4 AI-usage repository merge-latency regression "
            "using the enriched 2025-2026 dataset."
        )
    )

    parser.add_argument(
        "--experience-history-csv",
        type=Path,
        default=None,
        help=(
            "Optional longer merged-PR history file. If omitted, contributor "
            "experience is computed within the top-4 2025-2026 input sample only."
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
        help=(
            "Standard-error estimator. HC3 is recommended because the top-4 "
            "sample has only four repositories."
        ),
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_csv = DEFAULT_INPUT_CSV
    analysis_csv = DEFAULT_ANALYSIS_CSV
    output_txt = DEFAULT_OUTPUT_TXT

    print("Running top-4 AI-usage merge-latency model with project-default paths.")
    print(f"Input CSV: {input_csv}")
    print(f"Analysis CSV: {analysis_csv}")
    print(f"Results TXT: {output_txt}")

    try:
        df, top_repos = build_analysis_dataset(
            input_csv=input_csv,
            output_csv=analysis_csv,
            candidate_repos=CANDIDATE_REPOS,
            top_n_repos=TOP_N_REPOS,
            experience_history_csv=args.experience_history_csv,
            require_enriched_controls=True,
        )

        estimate_model(
            df=df,
            output_txt=output_txt,
            top_repos=top_repos,
            time_fe=args.time_fe,
            covariance=args.covariance,
        )

    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

    print("")
    print(f"Saved analysis dataset: {analysis_csv}")
    print(f"Saved model results: {output_txt}")
    print(f"Saved coefficient table: {output_txt.with_suffix('.coef_table.csv')}")
    print(f"Saved repo balance table: {output_txt.with_suffix('.repo_balance.csv')}")
    print(f"Saved descriptives table: {output_txt.with_suffix('.descriptives_by_ai.csv')}")


if __name__ == "__main__":
    main()