#!/usr/bin/env python3
"""
ROBUSTNESS MODEL 1: SPLIT AI DEFINITION

Normal run from the project root:
    python3 25_26/combined_results/regression/robustness_models/robustness_1_split_ai_definition.py

This script uses project-default paths. If placed in:
    25_26/combined_results/regression/robustness_models/robustness_1_split_ai_definition.py

it reads:
    25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv

and writes all outputs to:
    25_26/combined_results/regression/robustness_models/results/robustness_1_split_ai_definition/
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional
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




def _find_combined_dir(start: Path) -> Optional[Path]:
    """Walk upwards to find the combined_results root folder."""
    for p in [start] + list(start.parents):
        if p.name == "combined_results":
            return p
        # Heuristic: combined dir contains these siblings
        if (p / "data_all_repos").exists() and (p / "regression").exists():
            return p
    return None


def _default_dirs() -> tuple[Path, Path]:
    """Return (data_dir, results_dir) using the repo folder convention."""
    script_dir = Path(__file__).resolve().parent
    script_name = Path(__file__).resolve().stem

    combined_dir = _find_combined_dir(script_dir)
    if combined_dir is not None:
        data_dir = combined_dir / "data_all_repos"
        results_dir = combined_dir / "regression" / "robustness_models" / "results" / script_name
        return data_dir, results_dir

    # Fallback when running outside the repository tree.
    data_dir = script_dir
    results_dir = script_dir / "results" / script_name
    return data_dir, results_dir


DATA_DIR, RESULTS_DIR = _default_dirs()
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
    Count previous merged PRs by the same author in the same repo before the
    current PR was created. This uses merged_at < current created_at.
    """
    if experience_history_csv is None:
        hist = analysis_df[["repo", "author", "created_at", "merged_at"]].copy()
    else:
        hist = _read_csv(experience_history_csv)
        _validate_columns(hist, {"repo", "author", "created_at", "merged_at"}, "Experience history CSV")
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
    for i, (repo, author, created_time) in enumerate(zip(repo_values, author_values, created_ns)):
        times = merge_times_by_author_repo.get((repo, author))
        experience[i] = 0 if times is None else int(np.searchsorted(times, created_time, side="left"))

    return pd.Series(experience, index=analysis_df.index, name="contributor_experience")


def build_analysis_dataset(
    input_csv: Path,
    output_csv: Path,
    repos: list[str] = TARGET_REPOS,
    experience_history_csv: Path | None = None,
) -> pd.DataFrame:
    df = _read_csv(input_csv)
    _validate_columns(df, REQUIRED_BASE_COLUMNS, "Input CSV")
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

    # Treatment definitions.
    df["ai_pr_author"] = df["ai_pr_author"].fillna(0).astype(int)
    df["ai_commit_level"] = df["ai_commit_level"].fillna(0).astype(int)
    df["AI"] = ((df["ai_pr_author"] == 1) | (df["ai_commit_level"] == 1)).astype(int)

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
        repos=repos,
        experience_history_csv=experience_history_csv,
    )
    df["log_contributor_experience"] = np.log1p(df["contributor_experience"])

    # Time fixed effects.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        df["year_month"] = df["created_at"].dt.to_period("M").astype(str)
    df["year"] = df["created_at"].dt.year.astype(str)

    df["created_date"] = df["created_at"].dt.date.astype(str)
    df["merged_date"] = df["merged_at"].dt.date.astype(str)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)
    return df


def _write_coefficient_interpretation(
    f,
    result,
    terms: list[str],
    label: str,
) -> None:
    f.write(f"{label} coefficient interpretation:\n")
    for term in terms:
        coef = result.params.get(term, np.nan)
        pval = result.pvalues.get(term, np.nan)
        if term in result.params:
            ci_low, ci_high = result.conf_int().loc[term].tolist()
        else:
            ci_low, ci_high = np.nan, np.nan
        pct_effect = 100 * (np.exp(coef) - 1)
        pct_low = 100 * (np.exp(ci_low) - 1)
        pct_high = 100 * (np.exp(ci_high) - 1)
        f.write(f"  {term} beta = {coef:.6f}\n")
        f.write(f"  {term} approximate percent effect = {pct_effect:.2f}%\n")
        f.write(f"  {term} 95% CI in percent terms = [{pct_low:.2f}%, {pct_high:.2f}%]\n")
        f.write(f"  {term} p-value = {pval:.6g}\n")
    f.write("\n")


def estimate_model(
    df: pd.DataFrame,
    output_txt: Path,
    covariance: str = "HC3",
) -> None:
    formula = "log_merge_latency ~ ai_pr_author + ai_commit_level + log_patch_size + log_num_commits + log_contributor_experience + C(repo) + C(year_month)"
    model_cols = ["log_merge_latency", "ai_pr_author", "ai_commit_level", "repo", "year_month", "log_patch_size", "log_num_commits", "log_contributor_experience"]
    model_df = df.dropna(subset=model_cols).copy()

    if model_df.empty:
        raise ValueError("No usable rows remain after dropping missing model variables.")

    if model_df[["ai_pr_author", "ai_commit_level"]].sum().sum() == 0:
        raise ValueError("The model sample has no AI-signal variation after filtering.")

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
        f.write("ROBUSTNESS MODEL 1: SPLIT AI DEFINITION\n")
        f.write("=" * len("ROBUSTNESS MODEL 1: SPLIT AI DEFINITION") + "\n\n")
        f.write("Purpose:\nThis model separates the combined AI indicator into ai_pr_author and ai_commit_level. It checks whether the result depends on merging the two AI signals into one treatment variable.\n\n")
        f.write(f"Formula:\n{formula}\n\n")
        f.write(f"Rows used: {len(model_df):,}\n")
        f.write(f"Repositories: {model_df['repo'].nunique()}\n")
        f.write("Time FE: year_month\n")
        f.write(f"Covariance estimator: {covariance_label}\n\n")
        _write_coefficient_interpretation(f, result, ["ai_pr_author", "ai_commit_level"], "Main")
        f.write("AI/human balance by repository:\n")
        f.write(repo_balance.to_string())
        f.write("\n\nDescriptive statistics by AI status:\n")
        f.write(descriptive.to_string())
        f.write("\n\nFull regression output:\n")
        f.write(str(result.summary()))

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
    parser = argparse.ArgumentParser(
        description="ROBUSTNESS MODEL 1: SPLIT AI DEFINITION. Uses default project input/output paths."
    )
    parser.add_argument(
        "--experience-history-csv",
        type=Path,
        default=None,
        help=(
            "Optional longer merged-PR history file. If omitted, contributor experience "
            "is computed within the enriched 2025-2026 sample only."
        ),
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

    print("Running ROBUSTNESS MODEL 1: SPLIT AI DEFINITION with project-default paths.")
    print(f"Input CSV: {input_csv}")
    print(f"Analysis CSV: {analysis_csv}")
    print(f"Results TXT: {output_txt}")

    try:
        df = build_analysis_dataset(
            input_csv=input_csv,
            output_csv=analysis_csv,
            experience_history_csv=args.experience_history_csv,
        )
        estimate_model(
            df=df,
            output_txt=output_txt,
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
