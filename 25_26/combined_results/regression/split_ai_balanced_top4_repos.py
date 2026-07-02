#!/usr/bin/env python3
"""
Split-AI balanced merge-latency regression for the top 4 AI-usage thesis repositories.

This script belongs in:
    25_26/combined_results/regression/split_ai_balanced_top4_repos.py

It follows the same regression model as the regression main model:

log_merge_latency_i =
    beta0 + beta1 AI_i
    + beta2 log_patch_size_i
    + beta3 log_num_commits_i
    + beta4 log_contributor_experience_i
    + RepoFE_i + TimeFE_i + eps_i

Balancing strategies:
    00_unbalanced_reference
        Keeps all usable PRs in the selected repositories. This is only a
        reference point, not a balanced analysis.

    01_balanced_1to1_by_repo_random
        Keeps all AI PRs and randomly samples the same number of human PRs
        within each repository.

    02_matched_1to1_by_repo_nearest
        Keeps all AI PRs and matches each to the nearest human PR from the same
        repository using standardized distance over log_patch_size,
        log_num_commits, log_contributor_experience, and created_month_index.

Normal run:
    python3 25_26/combined_results/regression/split_ai_balanced_top4_repos.py

Expected input:
    25_26/combined_results/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv

Outputs:
    25_26/combined_results/regression/results/balanced_top4_repos/
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


ANALYSIS_TITLE = "SPLIT-AI BALANCED TOP-4 REPOSITORIES MERGE-LATENCY ANALYSIS"
RESULT_FOLDER = "split_ai_balanced_top4_repos"
AUTO_SELECT_TOP_N = True
TOP_N_REPOS = 4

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

RANDOM_SEED = 42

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

MATCHING_COLUMNS = [
    "log_patch_size",
    "log_num_commits",
    "log_contributor_experience",
    "created_month_index",
]


def _default_data_dir() -> Path:
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "regression":
        return script_dir.parent / "data_all_repos"
    return script_dir


def _default_results_dir() -> Path:
    script_dir = Path(__file__).resolve().parent
    if script_dir.name == "regression":
        return script_dir / "results" / RESULT_FOLDER
    return script_dir / "results" / RESULT_FOLDER


DATA_DIR = _default_data_dir()
RESULTS_DIR = _default_results_dir()
DEFAULT_INPUT_CSV = DATA_DIR / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
DEFAULT_ANALYSIS_CSV = RESULTS_DIR / "00_analysis_dataset_before_balancing.csv"
DEFAULT_SUMMARY_TXT = RESULTS_DIR / "balanced_model_summary.txt"
DEFAULT_SUMMARY_CSV = RESULTS_DIR / "balanced_model_summary.csv"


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


def _select_top_ai_repos(df: pd.DataFrame, repos: list[str], top_n: int) -> list[str]:
    temp = df[df["repo"].isin(repos)].copy()
    temp["AI"] = (
        (temp["ai_pr_author"].fillna(0).astype(int) == 1)
        | (temp["ai_commit_level"].fillna(0).astype(int) == 1)
    ).astype(int)

    counts = temp.groupby("repo")["AI"].sum().sort_values(ascending=False)
    selected = counts.head(top_n).index.tolist()
    if len(selected) < top_n:
        raise ValueError(f"Only found {len(selected)} repos, but requested top {top_n}.")
    return selected


def _compute_contributor_experience(
    analysis_df: pd.DataFrame,
    repos: list[str],
    experience_history_csv: Path | None = None,
) -> pd.Series:
    """
    Count previous merged PRs by the same author in the same repo before the
    current PR was created. A previous PR counts only if merged_at is strictly
    earlier than the current PR's created_at.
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
        merge_times_by_author_repo[key] = group["merged_at"].sort_values().astype("int64").to_numpy()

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
    repos: list[str],
    experience_history_csv: Path | None = None,
) -> tuple[pd.DataFrame, list[str]]:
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

    df = df[df["repo"].isin(repos)].copy()
    df = df.dropna(subset=["created_at", "merged_at", "author", "repo"]).copy()

    selected_repos = list(repos)
    if AUTO_SELECT_TOP_N:
        selected_repos = _select_top_ai_repos(df, repos, TOP_N_REPOS)
        df = df[df["repo"].isin(selected_repos)].copy()

    df["merge_latency_hours"] = (df["merged_at"] - df["created_at"]).dt.total_seconds() / 3600.0
    df = df[df["merge_latency_hours"] >= 0].copy()
    df["log_merge_latency"] = np.log1p(df["merge_latency_hours"])

    df["AI"] = (
        (df["ai_pr_author"].fillna(0).astype(int) == 1)
        | (df["ai_commit_level"].fillna(0).astype(int) == 1)
    ).astype(int)

    if "patch_size" not in df.columns or df["patch_size"].isna().all():
        df["patch_size"] = df["additions"].fillna(0) + df["deletions"].fillna(0)
    else:
        missing_patch = df["patch_size"].isna()
        df.loc[missing_patch, "patch_size"] = (
            df.loc[missing_patch, "additions"].fillna(0)
            + df.loc[missing_patch, "deletions"].fillna(0)
        )

    df["num_commits"] = df["num_commits"].fillna(0)
    df["log_patch_size"] = np.log1p(df["patch_size"].fillna(0))
    df["log_num_commits"] = np.log1p(df["num_commits"])

    df["contributor_experience"] = _compute_contributor_experience(
        analysis_df=df,
        repos=selected_repos,
        experience_history_csv=experience_history_csv,
    )
    df["log_contributor_experience"] = np.log1p(df["contributor_experience"])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        df["year_month"] = df["created_at"].dt.to_period("M").astype(str)
    df["year"] = df["created_at"].dt.year.astype(str)

    df["created_date"] = df["created_at"].dt.date.astype(str)
    df["merged_date"] = df["merged_at"].dt.date.astype(str)
    df["created_month_index"] = df["created_at"].dt.year.astype(int) * 12 + df["created_at"].dt.month.astype(int)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)
    return df, selected_repos


def make_unbalanced_reference(df: pd.DataFrame) -> pd.DataFrame:
    return df.copy()


def make_random_balanced_1to1(df: pd.DataFrame, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """Within each repo, keep all AI PRs and randomly sample the same number of human PRs."""
    rng = np.random.default_rng(seed)
    pieces = []

    for repo, group in df.groupby("repo", sort=False):
        ai = group[group["AI"] == 1]
        human = group[group["AI"] == 0]

        if ai.empty or human.empty:
            print(f"[warn] Skipping {repo} in random balancing: ai={len(ai)}, human={len(human)}")
            continue

        n = min(len(ai), len(human))
        sampled_human_idx = rng.choice(human.index.to_numpy(), size=n, replace=False)
        sampled_ai = ai.sample(n=n, random_state=seed) if len(ai) > n else ai
        pieces.append(sampled_ai)
        pieces.append(human.loc[sampled_human_idx])

    if not pieces:
        raise ValueError("Random balancing produced no usable rows.")

    return pd.concat(pieces, axis=0).sort_values(["repo", "created_at", "AI"]).copy()


def _standardize_for_distance(ai: pd.DataFrame, human: pd.DataFrame, cols: list[str]) -> tuple[np.ndarray, np.ndarray]:
    combined = pd.concat([ai[cols], human[cols]], axis=0).astype(float)
    means = combined.mean(axis=0)
    stds = combined.std(axis=0, ddof=0).replace(0, 1.0)
    ai_z = ((ai[cols].astype(float) - means) / stds).to_numpy()
    human_z = ((human[cols].astype(float) - means) / stds).to_numpy()
    return ai_z, human_z


def make_nearest_neighbor_matched_1to1(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Within each repo, match every AI PR to the closest unused human PR."""
    matched_rows = []
    pair_rows = []
    pair_id = 0

    if "html_url" not in df.columns:
        df = df.copy()
        df["html_url"] = ""

    for repo, group in df.groupby("repo", sort=False):
        group = group.dropna(subset=MATCHING_COLUMNS).copy()
        ai = group[group["AI"] == 1].copy()
        human = group[group["AI"] == 0].copy()

        if ai.empty or human.empty:
            print(f"[warn] Skipping {repo} in nearest matching: ai={len(ai)}, human={len(human)}")
            continue

        ai_z, human_z = _standardize_for_distance(ai, human, MATCHING_COLUMNS)
        ai_order = np.argsort(-np.linalg.norm(ai_z, axis=1))
        available_human_positions = set(range(len(human)))

        ai_indices = ai.index.to_numpy()
        human_indices = human.index.to_numpy()

        for ai_pos in ai_order:
            if not available_human_positions:
                break

            human_pos_list = np.array(sorted(available_human_positions))
            distances = np.linalg.norm(human_z[human_pos_list] - ai_z[ai_pos], axis=1)
            best_human_pos = int(human_pos_list[int(np.argmin(distances))])
            distance = float(np.min(distances))
            available_human_positions.remove(best_human_pos)

            ai_row = df.loc[ai_indices[ai_pos]].copy()
            human_row = df.loc[human_indices[best_human_pos]].copy()

            pair_id += 1
            ai_row["matched_pair_id"] = pair_id
            human_row["matched_pair_id"] = pair_id
            ai_row["matched_role"] = "ai"
            human_row["matched_role"] = "human"
            ai_row["matching_distance"] = distance
            human_row["matching_distance"] = distance

            matched_rows.append(ai_row)
            matched_rows.append(human_row)

            pair_rows.append({
                "matched_pair_id": pair_id,
                "repo": repo,
                "distance": distance,
                "ai_pr_number": ai_row.get("pr_number"),
                "human_pr_number": human_row.get("pr_number"),
                "ai_html_url": ai_row.get("html_url", ""),
                "human_html_url": human_row.get("html_url", ""),
                "ai_log_patch_size": ai_row.get("log_patch_size"),
                "human_log_patch_size": human_row.get("log_patch_size"),
                "ai_log_num_commits": ai_row.get("log_num_commits"),
                "human_log_num_commits": human_row.get("log_num_commits"),
                "ai_log_contributor_experience": ai_row.get("log_contributor_experience"),
                "human_log_contributor_experience": human_row.get("log_contributor_experience"),
                "ai_year_month": ai_row.get("year_month"),
                "human_year_month": human_row.get("year_month"),
            })

    if not matched_rows:
        raise ValueError("Nearest-neighbour matching produced no usable rows.")

    matched_df = pd.DataFrame(matched_rows).sort_values(["repo", "matched_pair_id", "AI"]).copy()
    pairs_df = pd.DataFrame(pair_rows).sort_values(["repo", "matched_pair_id"]).copy()
    return matched_df, pairs_df


def estimate_model_for_sample(
    sample_df: pd.DataFrame,
    sample_name: str,
    output_dir: Path,
    selected_repos: list[str],
    time_fe: str,
    covariance: str,
) -> dict[str, float | str | int]:
    """
    Estimate the split-AI model on a balanced sample.

    Important: the sample is still balanced using the combined AI indicator
    (AI = ai_pr_author OR ai_commit_level), but the regression separates the
    two AI signals to test whether they behave differently.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    controls = ["log_patch_size", "log_num_commits", "log_contributor_experience"]
    model_cols = [
        "log_merge_latency",
        "AI",
        "ai_pr_author",
        "ai_commit_level",
        "repo",
        time_fe,
    ] + controls
    model_df = sample_df.dropna(subset=model_cols).copy()

    if model_df.empty:
        raise ValueError(f"{sample_name}: no rows remain after dropping missing model variables.")
    if model_df["AI"].nunique() < 2:
        raise ValueError(f"{sample_name}: no combined AI/human variation after filtering.")
    if model_df[["ai_pr_author", "ai_commit_level"]].sum().sum() == 0:
        raise ValueError(f"{sample_name}: no split-AI signal variation after filtering.")

    formula = (
        "log_merge_latency ~ ai_pr_author"
        " + ai_commit_level"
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

    def term_stats(term: str) -> dict[str, float]:
        coef = result.params.get(term, np.nan)
        if term in result.params:
            ci = result.conf_int().loc[term].tolist()
            p_value = result.pvalues.get(term, np.nan)
        else:
            ci = [np.nan, np.nan]
            p_value = np.nan
        return {
            "beta": float(coef),
            "percent_effect": float(100 * (np.exp(coef) - 1)),
            "percent_ci_low": float(100 * (np.exp(ci[0]) - 1)),
            "percent_ci_high": float(100 * (np.exp(ci[1]) - 1)),
            "p_value": float(p_value),
        }

    pr_author = term_stats("ai_pr_author")
    commit_level = term_stats("ai_commit_level")

    repo_balance = (
        model_df.groupby("repo")["AI"]
        .agg(total="count", ai="sum")
        .assign(human=lambda x: x["total"] - x["ai"])
        .sort_values("ai", ascending=False)
    )

    split_signal_balance = model_df.groupby("repo").agg(
        total=("AI", "count"),
        combined_ai=("AI", "sum"),
        ai_pr_author=("ai_pr_author", "sum"),
        ai_commit_level=("ai_commit_level", "sum"),
    )
    split_signal_balance["human"] = split_signal_balance["total"] - split_signal_balance["combined_ai"]
    split_signal_balance = split_signal_balance.sort_values("combined_ai", ascending=False)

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

    model_df.to_csv(output_dir / "analysis_dataset.csv", index=False)
    repo_balance.to_csv(output_dir / "repo_balance.csv")
    split_signal_balance.to_csv(output_dir / "split_signal_balance_by_repo.csv")
    descriptive.to_csv(output_dir / "descriptives_by_combined_ai.csv")
    coef_table.to_csv(output_dir / "split_ai_model_results.coef_table.csv", index=False)

    report = []
    report.append(f"{sample_name.upper()} SPLIT-AI MERGE-LATENCY MODEL")
    report.append("=" * len(report[0]))
    report.append("")
    report.append("Repositories included:")
    for repo in selected_repos:
        report.append(f"  - {repo}")
    report.append("")
    report.append("Formula:")
    report.append(formula)
    report.append("")
    report.append(f"Rows used: {len(model_df):,}")
    report.append(f"Repositories: {model_df['repo'].nunique()}")
    report.append(f"Time FE: {time_fe}")
    report.append(f"Covariance estimator: {covariance_label}")
    report.append("")
    report.append("Split-AI coefficient interpretation:")
    report.append(f"  ai_pr_author beta = {pr_author['beta']:.6f}")
    report.append(f"  ai_pr_author percent effect = {pr_author['percent_effect']:.2f}%")
    report.append(f"  ai_pr_author 95% CI = [{pr_author['percent_ci_low']:.2f}%, {pr_author['percent_ci_high']:.2f}%]")
    report.append(f"  ai_pr_author p-value = {pr_author['p_value']:.6g}")
    report.append(f"  ai_commit_level beta = {commit_level['beta']:.6f}")
    report.append(f"  ai_commit_level percent effect = {commit_level['percent_effect']:.2f}%")
    report.append(f"  ai_commit_level 95% CI = [{commit_level['percent_ci_low']:.2f}%, {commit_level['percent_ci_high']:.2f}%]")
    report.append(f"  ai_commit_level p-value = {commit_level['p_value']:.6g}")
    report.append("")
    report.append("Combined AI/human balance by repository:")
    report.append(repo_balance.to_string())
    report.append("")
    report.append("Split signal balance by repository:")
    report.append(split_signal_balance.to_string())
    report.append("")
    report.append("Descriptive statistics by combined AI status:")
    report.append(descriptive.to_string())
    report.append("")
    report.append("Full regression output:")
    report.append(str(result.summary()))

    (output_dir / "split_ai_model_results.txt").write_text("\n".join(report), encoding="utf-8")

    return {
        "sample": sample_name,
        "rows": int(len(model_df)),
        "repos": int(model_df["repo"].nunique()),
        "combined_ai_rows": int(model_df["AI"].sum()),
        "human_rows": int((model_df["AI"] == 0).sum()),
        "ai_pr_author_rows": int(model_df["ai_pr_author"].sum()),
        "ai_commit_level_rows": int(model_df["ai_commit_level"].sum()),
        "ai_pr_author_beta": pr_author["beta"],
        "ai_pr_author_percent_effect": pr_author["percent_effect"],
        "ai_pr_author_percent_ci_low": pr_author["percent_ci_low"],
        "ai_pr_author_percent_ci_high": pr_author["percent_ci_high"],
        "ai_pr_author_p_value": pr_author["p_value"],
        "ai_commit_level_beta": commit_level["beta"],
        "ai_commit_level_percent_effect": commit_level["percent_effect"],
        "ai_commit_level_percent_ci_low": commit_level["percent_ci_low"],
        "ai_commit_level_percent_ci_high": commit_level["percent_ci_high"],
        "ai_commit_level_p_value": commit_level["p_value"],
        "r_squared": float(result.rsquared),
        "time_fe": time_fe,
        "covariance": covariance_label,
    }

def write_overall_summary(
    summary_rows: list[dict[str, float | str | int]],
    selected_repos: list[str],
    output_txt: Path,
    output_csv: Path,
    base_balance: pd.DataFrame,
) -> None:
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(output_csv, index=False)

    lines = []
    lines.append(ANALYSIS_TITLE)
    lines.append("=" * len(lines[0]))
    lines.append("")
    lines.append("Purpose:")
    lines.append("This analysis checks whether the split-AI regression changes when the data is balanced. The sample is balanced using the combined AI indicator, while the regression separates ai_pr_author and ai_commit_level.")
    lines.append("")
    lines.append("Balancing strategies:")
    lines.append("  00_unbalanced_reference: all usable PRs in the selected repositories; included only for comparison.")
    lines.append("  01_balanced_1to1_by_repo_random: all AI PRs plus the same number of randomly selected human PRs within each repository.")
    lines.append("  02_matched_1to1_by_repo_nearest: all AI PRs plus one nearest human PR from the same repository, matched on patch size, commits, contributor experience, and month.")
    lines.append("")
    lines.append("Repositories included:")
    for repo in selected_repos:
        lines.append(f"  - {repo}")
    lines.append("")
    lines.append("Combined AI/human balance before balancing:")
    lines.append("")
    lines.append(base_balance.to_string())
    lines.append("")
    lines.append("Model summary table:")
    lines.append("")
    lines.append(summary_df.to_string(index=False))
    lines.append("")
    lines.append("How to interpret this file:")
    lines.append("If the ai_pr_author and ai_commit_level coefficients remain similar across random balancing and nearest-neighbour matching, the split-AI result is more stable.")
    lines.append("If the random-balanced result is significant but the nearest-neighbour result is not, then the result is sensitive to which human PRs are used as controls.")
    lines.append("The nearest-neighbour matched sample is usually more informative than random downsampling because it compares AI PRs with more similar human PRs.")

    output_txt.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run balanced merge-latency regressions with project-default paths.")
    parser.add_argument(
        "--experience-history-csv",
        type=Path,
        default=None,
        help="Optional longer merged-PR history file for contributor experience.",
    )
    parser.add_argument(
        "--time-fe",
        choices=["year_month", "year"],
        default="year_month",
        help="Time fixed-effect granularity. Default: year_month, matching the main model.",
    )
    parser.add_argument(
        "--covariance",
        choices=["HC3", "repo_cluster"],
        default="HC3",
        help="Standard-error estimator. HC3 is recommended with few repositories.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    print("Running balanced merge-latency regression with project-default paths.")
    print(f"Input CSV: {DEFAULT_INPUT_CSV}")
    print(f"Results folder: {RESULTS_DIR}")

    try:
        df, selected_repos = build_analysis_dataset(
            input_csv=DEFAULT_INPUT_CSV,
            output_csv=DEFAULT_ANALYSIS_CSV,
            repos=TARGET_REPOS,
            experience_history_csv=args.experience_history_csv,
        )

        base_balance = (
            df.groupby("repo")["AI"]
            .agg(total="count", ai="sum")
            .assign(human=lambda x: x["total"] - x["ai"])
            .sort_values("ai", ascending=False)
        )

        samples: list[tuple[str, pd.DataFrame, pd.DataFrame | None]] = []
        samples.append(("00_unbalanced_reference", make_unbalanced_reference(df), None))
        samples.append(("01_balanced_1to1_by_repo_random", make_random_balanced_1to1(df), None))

        matched_df, matched_pairs = make_nearest_neighbor_matched_1to1(df)
        samples.append(("02_matched_1to1_by_repo_nearest", matched_df, matched_pairs))

        summary_rows = []
        for sample_name, sample_df, pairs_df in samples:
            sample_dir = RESULTS_DIR / sample_name
            print(f"\n--- Running {sample_name} ---")
            result_row = estimate_model_for_sample(
                sample_df=sample_df,
                sample_name=sample_name,
                output_dir=sample_dir,
                selected_repos=selected_repos,
                time_fe=args.time_fe,
                covariance=args.covariance,
            )
            summary_rows.append(result_row)

            if pairs_df is not None:
                pairs_df.to_csv(sample_dir / "matched_pairs.csv", index=False)

        write_overall_summary(
            summary_rows=summary_rows,
            selected_repos=selected_repos,
            output_txt=DEFAULT_SUMMARY_TXT,
            output_csv=DEFAULT_SUMMARY_CSV,
            base_balance=base_balance,
        )

    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

    print("")
    print(f"Saved overall summary: {DEFAULT_SUMMARY_TXT}")
    print(f"Saved overall summary CSV: {DEFAULT_SUMMARY_CSV}")
    print(f"Saved outputs under: {RESULTS_DIR}")


if __name__ == "__main__":
    main()
