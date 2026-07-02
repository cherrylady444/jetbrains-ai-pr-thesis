#!/usr/bin/env python3
"""
Balanced merge-latency analysis for STRICT AI-author PRs, using enriched controls.

Purpose
-------
This script takes the strict PR-author dataset:

    25_26/pr_author_level/data/ai_author_prs_2025_2026.csv

and merges it with the enriched combined dataset:

    25_26/combined_V2/data_all_repos/all_repos_ai_assisted_prs_2025_2026_enriched.csv

The merge is done by:

    repo + pr_number

This lets the strict AI-author analysis use the same important controls as the
main regression model:

    - patch_size
    - num_commits
    - contributor_experience
    - repository fixed effects
    - time fixed effects

Main model
----------
For multi-repository samples:

    log_merge_latency ~ AI_AUTHOR
                      + log_patch_size
                      + log_num_commits
                      + log_contributor_experience
                      + C(repo)
                      + C(year)

For single-repository samples, C(repo) is automatically removed.

Balancing strategies
--------------------
The script produces the same types of balanced analyses used earlier:

    00_unbalanced_reference
        All usable PRs in the sample.

    01_balanced_1to1_by_repo_random
        For each AI-author PR, randomly select one human PR from the same repo.

    02_matched_1to1_by_repo_nearest
        For each AI-author PR, select the nearest human PR from the same repo
        using standardized distance over:
            log_patch_size
            log_num_commits
            log_contributor_experience
            created_month_index

Analyses produced
-----------------
1. all_available_ai_author_prs
   Uses all 86 AI-author PRs and all comparable human PRs.

2. highest_ai_author_repo_only
   Uses only the repository with the highest number of AI-author PRs.
   In the current data this is expected to be ideavim.

Normal run
----------
From the project root:

    python3 25_26/pr_author_level/balanced_ai_author_merge_latency_with_enriched_controls.py

Recommended location
--------------------
Place this file in:

    25_26/pr_author_level/

Outputs
-------
    25_26/pr_author_level/results/balanced_ai_author_2025_2026_with_enriched_controls/
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


RANDOM_SEED = 42

AI_AUTHOR_REQUIRED_COLUMNS = {
    "repo",
    "pr_number",
    "author",
    "created_at",
    "merged_at",
    "ai_pr_author",
}

ENRICHED_REQUIRED_COLUMNS = {
    "repo",
    "pr_number",
    "additions",
    "deletions",
    "patch_size",
    "num_commits",
    "changed_files",
}


def _script_dir() -> Path:
    return Path(__file__).resolve().parent


def _default_paths() -> tuple[Path, Path, Path]:
    """Return default ai-author input, enriched input, and results directory."""
    script_dir = _script_dir()

    # Expected placement: V6/25_26/pr_author_level/script.py
    if script_dir.name == "pr_author_level":
        year_dir = script_dir.parent              # V6/25_26
        v6_dir = year_dir.parent                  # V6
        ai_author_csv = script_dir / "data" / "ai_author_prs_2025_2026.csv"
        enriched_csv = year_dir / "combined_V2" / "data_all_repos" / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
        results_dir = script_dir / "results" / "balanced_ai_author_2025_2026_with_enriched_controls"
        return ai_author_csv, enriched_csv, results_dir

    # Fallback for testing from a flat folder.
    ai_author_csv = script_dir / "ai_author_prs_2025_2026.csv"
    enriched_csv = script_dir / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
    results_dir = script_dir / "results" / "balanced_ai_author_2025_2026_with_enriched_controls"
    return ai_author_csv, enriched_csv, results_dir


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return pd.read_csv(path, low_memory=False)


def _validate_columns(df: pd.DataFrame, required: set[str], label: str) -> None:
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"{label} is missing required columns: {missing}")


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


def _compute_contributor_experience(df: pd.DataFrame) -> pd.Series:
    """
    Count previous merged PRs by same author in same repo before current PR creation.

    This uses merged_at < current created_at, which is the theoretically correct
    definition: only PRs that were already merged at the time of PR creation count
    as prior successful contributor experience.
    """
    hist = df[["repo", "author", "created_at", "merged_at"]].dropna(
        subset=["repo", "author", "created_at", "merged_at"]
    ).copy()

    merge_times_by_author_repo: dict[tuple[str, str], np.ndarray] = {}
    for key, group in hist.groupby(["repo", "author"], sort=False):
        times = group["merged_at"].sort_values().astype("int64").to_numpy()
        merge_times_by_author_repo[key] = times

    created_ns = df["created_at"].astype("int64").to_numpy()
    repos = df["repo"].astype(str).to_numpy()
    authors = df["author"].astype(str).to_numpy()

    experience = np.zeros(len(df), dtype=int)
    for i, (repo, author, created_time) in enumerate(zip(repos, authors, created_ns)):
        times = merge_times_by_author_repo.get((repo, author))
        if times is None:
            experience[i] = 0
        else:
            experience[i] = int(np.searchsorted(times, created_time, side="left"))

    return pd.Series(experience, index=df.index, name="contributor_experience")


def build_analysis_dataset(ai_author_csv: Path, enriched_csv: Path, output_csv: Path) -> pd.DataFrame:
    """Merge strict AI-author labels with enriched controls and build model variables."""
    ai_df = _read_csv(ai_author_csv)
    enriched = _read_csv(enriched_csv)

    _validate_columns(ai_df, AI_AUTHOR_REQUIRED_COLUMNS, "AI-author CSV")
    _validate_columns(enriched, ENRICHED_REQUIRED_COLUMNS, "Enriched CSV")

    ai_df = _coerce_datetime(ai_df, ["created_at", "merged_at", "closed_at"])
    ai_df = _coerce_numeric(ai_df, ["pr_number", "ai_pr_author"])

    enriched_keep = [
        "repo",
        "pr_number",
        "additions",
        "deletions",
        "patch_size",
        "num_commits",
        "changed_files",
        "comments",
        "review_comments",
        "github_author_association",
        "github_api_error",
    ]
    enriched_keep = [c for c in enriched_keep if c in enriched.columns]
    enriched = enriched[enriched_keep].copy()
    enriched = _coerce_numeric(
        enriched,
        ["pr_number", "additions", "deletions", "patch_size", "num_commits", "changed_files", "comments", "review_comments"],
    )

    # Merge strict label file with enriched metadata.
    df = ai_df.merge(
        enriched,
        on=["repo", "pr_number"],
        how="left",
        validate="one_to_one",
        indicator="enriched_merge_status",
    )

    # Keep merged PRs with valid timestamps.
    df = df.dropna(subset=["repo", "pr_number", "author", "created_at", "merged_at"]).copy()

    # Build outcome.
    df["merge_latency_hours"] = (df["merged_at"] - df["created_at"]).dt.total_seconds() / 3600.0
    df = df[df["merge_latency_hours"] >= 0].copy()
    df["log_merge_latency"] = np.log1p(df["merge_latency_hours"])

    # Strict treatment: AI author only.
    df["AI_AUTHOR"] = df["ai_pr_author"].fillna(0).astype(int)

    # Enriched controls.
    if "patch_size" not in df.columns or df["patch_size"].isna().all():
        df["patch_size"] = df["additions"].fillna(0) + df["deletions"].fillna(0)
    else:
        missing_patch = df["patch_size"].isna()
        df.loc[missing_patch, "patch_size"] = (
            df.loc[missing_patch, "additions"].fillna(0) + df.loc[missing_patch, "deletions"].fillna(0)
        )

    df["log_patch_size"] = np.log1p(df["patch_size"].fillna(0))
    df["log_num_commits"] = np.log1p(df["num_commits"].fillna(0))
    df["log_changed_files"] = np.log1p(df["changed_files"].fillna(0)) if "changed_files" in df.columns else np.nan

    # Contributor experience computed on this strict AI-author dataset.
    df["contributor_experience"] = _compute_contributor_experience(df)
    df["log_contributor_experience"] = np.log1p(df["contributor_experience"])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        df["year_month"] = df["created_at"].dt.to_period("M").astype(str)

    df["year"] = df["created_at"].dt.year.astype(str)
    df["created_month_index"] = df["created_at"].dt.year * 12 + df["created_at"].dt.month
    df["created_date"] = df["created_at"].dt.date.astype(str)
    df["merged_date"] = df["merged_at"].dt.date.astype(str)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)
    return df


def _random_1to1_by_repo(df: pd.DataFrame) -> pd.DataFrame:
    """For each repo, keep all AI-author PRs and sample the same number of human PRs."""
    rng = np.random.default_rng(RANDOM_SEED)
    parts = []

    for repo, group in df.groupby("repo", sort=False):
        ai = group[group["AI_AUTHOR"] == 1]
        human = group[group["AI_AUTHOR"] == 0]

        if len(ai) == 0 or len(human) == 0:
            continue

        n = min(len(ai), len(human))
        ai_sample = ai.sample(n=n, random_state=RANDOM_SEED) if len(ai) > n else ai.copy()
        human_sample = human.sample(n=n, random_state=int(rng.integers(0, 1_000_000)))
        parts.append(pd.concat([ai_sample, human_sample], ignore_index=True))

    if not parts:
        return pd.DataFrame(columns=df.columns)

    return pd.concat(parts, ignore_index=True)


def _standardized_distance_matrix(ai_x: np.ndarray, human_x: np.ndarray) -> np.ndarray:
    combined = np.vstack([ai_x, human_x])
    center = np.nanmean(combined, axis=0)
    scale = np.nanstd(combined, axis=0)
    scale[scale == 0] = 1.0

    ai_z = (ai_x - center) / scale
    human_z = (human_x - center) / scale

    # Squared Euclidean distance, then sqrt.
    diff = ai_z[:, None, :] - human_z[None, :, :]
    return np.sqrt(np.sum(diff * diff, axis=2))


def _nearest_1to1_by_repo(df: pd.DataFrame, match_cols: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Nearest-neighbour 1:1 matching without replacement within each repository."""
    matched_rows = []
    pair_rows = []

    for repo, group in df.groupby("repo", sort=False):
        ai = group[group["AI_AUTHOR"] == 1].copy()
        human = group[group["AI_AUTHOR"] == 0].copy()

        if len(ai) == 0 or len(human) == 0:
            continue

        n = min(len(ai), len(human))
        ai = ai.sort_values("created_at").head(n).copy()
        human = human.copy()

        ai_x = ai[match_cols].to_numpy(dtype=float)
        human_x = human[match_cols].to_numpy(dtype=float)
        distances = _standardized_distance_matrix(ai_x, human_x)

        available_human_positions = set(range(len(human)))
        selected_ai_indices = []
        selected_human_indices = []

        # Greedy matching: handle AI PRs with their closest available human PR.
        for ai_pos in range(len(ai)):
            available = np.array(sorted(available_human_positions), dtype=int)
            if len(available) == 0:
                break

            local_distances = distances[ai_pos, available]
            best_human_pos = int(available[np.argmin(local_distances)])
            available_human_positions.remove(best_human_pos)

            selected_ai_indices.append(ai.index[ai_pos])
            selected_human_indices.append(human.index[best_human_pos])

            ai_row = ai.iloc[ai_pos]
            human_row = human.iloc[best_human_pos]
            pair_rows.append(
                {
                    "repo": repo,
                    "ai_pr_number": ai_row["pr_number"],
                    "human_pr_number": human_row["pr_number"],
                    "ai_author": ai_row["author"],
                    "human_author": human_row["author"],
                    "ai_html_url": ai_row.get("html_url", ""),
                    "human_html_url": human_row.get("html_url", ""),
                    "distance": float(distances[ai_pos, best_human_pos]),
                    "ai_log_patch_size": ai_row["log_patch_size"],
                    "human_log_patch_size": human_row["log_patch_size"],
                    "ai_log_num_commits": ai_row["log_num_commits"],
                    "human_log_num_commits": human_row["log_num_commits"],
                    "ai_log_contributor_experience": ai_row["log_contributor_experience"],
                    "human_log_contributor_experience": human_row["log_contributor_experience"],
                    "ai_created_month_index": ai_row["created_month_index"],
                    "human_created_month_index": human_row["created_month_index"],
                }
            )

        matched_rows.append(df.loc[selected_ai_indices + selected_human_indices].copy())

    if not matched_rows:
        return pd.DataFrame(columns=df.columns), pd.DataFrame()

    matched = pd.concat(matched_rows, ignore_index=True)
    pairs = pd.DataFrame(pair_rows)
    return matched, pairs


def _formula_for_sample(df: pd.DataFrame, time_fe: str) -> str:
    rhs = [
        "AI_AUTHOR",
        "log_patch_size",
        "log_num_commits",
        "log_contributor_experience",
    ]

    if df["repo"].nunique() > 1:
        rhs.append("C(repo)")

    if df[time_fe].nunique() > 1:
        rhs.append(f"C({time_fe})")

    return "log_merge_latency ~ " + " + ".join(rhs)


def _estimate_and_save(sample_df: pd.DataFrame, out_dir: Path, label: str, time_fe: str) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    needed_cols = [
        "log_merge_latency",
        "AI_AUTHOR",
        "log_patch_size",
        "log_num_commits",
        "log_contributor_experience",
        "repo",
        time_fe,
    ]
    model_df = sample_df.dropna(subset=needed_cols).copy()

    if model_df.empty:
        raise ValueError(f"{label}: no rows remain after dropping missing model variables.")
    if model_df["AI_AUTHOR"].nunique() < 2:
        raise ValueError(f"{label}: no AI/human variation remains.")

    formula = _formula_for_sample(model_df, time_fe=time_fe)
    result = smf.ols(formula=formula, data=model_df).fit(cov_type="HC3")

    coef = result.params.get("AI_AUTHOR", np.nan)
    p_value = result.pvalues.get("AI_AUTHOR", np.nan)
    ci = result.conf_int().loc["AI_AUTHOR"].tolist() if "AI_AUTHOR" in result.params else [np.nan, np.nan]

    pct = 100 * (np.exp(coef) - 1)
    pct_low = 100 * (np.exp(ci[0]) - 1)
    pct_high = 100 * (np.exp(ci[1]) - 1)

    repo_balance = (
        model_df.groupby("repo")["AI_AUTHOR"]
        .agg(total="count", ai_author="sum")
        .assign(human=lambda x: x["total"] - x["ai_author"])
        .sort_values("ai_author", ascending=False)
    )

    descriptives = model_df.groupby("AI_AUTHOR").agg(
        n=("AI_AUTHOR", "size"),
        mean_merge_latency_hours=("merge_latency_hours", "mean"),
        median_merge_latency_hours=("merge_latency_hours", "median"),
        mean_patch_size=("patch_size", "mean"),
        median_patch_size=("patch_size", "median"),
        mean_num_commits=("num_commits", "mean"),
        median_num_commits=("num_commits", "median"),
        mean_contributor_experience=("contributor_experience", "mean"),
        median_contributor_experience=("contributor_experience", "median"),
    )

    report = []
    report.append(f"{label.upper()} STRICT AI-AUTHOR MERGE-LATENCY MODEL")
    report.append("=" * (len(report[0])))
    report.append("")
    report.append("Formula:")
    report.append(formula)
    report.append("")
    report.append(f"Rows used: {len(model_df):,}")
    report.append(f"Repositories: {model_df['repo'].nunique()}")
    report.append(f"Time FE: {time_fe}")
    report.append("Covariance estimator: HC3 robust SE")
    report.append("")
    report.append("AI-author coefficient interpretation:")
    report.append(f"  beta_AI_AUTHOR = {coef:.6f}")
    report.append(f"  Approximate percent effect = {pct:.2f}%")
    report.append(f"  95% CI in percent terms = [{pct_low:.2f}%, {pct_high:.2f}%]")
    report.append(f"  p-value = {p_value:.6g}")
    report.append("")
    report.append("AI-author/human balance by repository:")
    report.append(repo_balance.to_string())
    report.append("")
    report.append("Descriptive statistics by AI-author status:")
    report.append(descriptives.to_string())
    report.append("")
    report.append("Full regression output:")
    report.append(str(result.summary()))

    (out_dir / "merge_latency_model_results.txt").write_text("\n".join(report), encoding="utf-8")

    coef_table = pd.DataFrame(
        {
            "term": result.params.index,
            "coef": result.params.values,
            "std_err": result.bse.values,
            "t": result.tvalues.values,
            "p_value": result.pvalues.values,
        }
    )
    conf = result.conf_int()
    coef_table["ci_low"] = conf[0].values
    coef_table["ci_high"] = conf[1].values

    sample_df.to_csv(out_dir / "analysis_dataset.csv", index=False)
    repo_balance.to_csv(out_dir / "repo_balance.csv")
    descriptives.to_csv(out_dir / "descriptives_by_ai_author.csv")
    coef_table.to_csv(out_dir / "merge_latency_model_results.coef_table.csv", index=False)

    return {
        "sample": label,
        "rows": len(model_df),
        "repos": model_df["repo"].nunique(),
        "ai_author_prs": int(model_df["AI_AUTHOR"].sum()),
        "human_prs": int((model_df["AI_AUTHOR"] == 0).sum()),
        "ai_author_percent_effect": pct,
        "ai_author_percent_ci_low": pct_low,
        "ai_author_percent_ci_high": pct_high,
        "ai_author_p_value": p_value,
        "r_squared": result.rsquared,
        "formula": formula,
    }


def run_balanced_suite(df: pd.DataFrame, out_dir: Path, time_fe: str) -> pd.DataFrame:
    """Run unbalanced, random balanced, and nearest-neighbour matched analyses."""
    out_dir.mkdir(parents=True, exist_ok=True)

    match_cols = [
        "log_patch_size",
        "log_num_commits",
        "log_contributor_experience",
        "created_month_index",
    ]

    # Keep rows usable for matching and modelling.
    usable = df.dropna(
        subset=["log_merge_latency", "AI_AUTHOR", "repo", time_fe] + match_cols
    ).copy()

    summaries = []

    samples: list[tuple[str, pd.DataFrame, pd.DataFrame | None]] = []
    samples.append(("00_unbalanced_reference", usable, None))

    random_balanced = _random_1to1_by_repo(usable)
    samples.append(("01_balanced_1to1_by_repo_random", random_balanced, None))

    matched, pairs = _nearest_1to1_by_repo(usable, match_cols=match_cols)
    samples.append(("02_matched_1to1_by_repo_nearest", matched, pairs))

    for label, sample_df, pairs_df in samples:
        sample_out = out_dir / label
        if sample_df.empty:
            continue
        if pairs_df is not None:
            sample_out.mkdir(parents=True, exist_ok=True)
            pairs_df.to_csv(sample_out / "matched_pairs.csv", index=False)
        summaries.append(_estimate_and_save(sample_df, sample_out, label=label, time_fe=time_fe))

    summary = pd.DataFrame(summaries)
    summary.to_csv(out_dir / "balanced_model_summary.csv", index=False)

    with open(out_dir / "balanced_model_summary.txt", "w", encoding="utf-8") as f:
        f.write("BALANCED STRICT AI-AUTHOR MERGE-LATENCY ANALYSIS\n")
        f.write("=================================================\n\n")
        f.write(f"Time FE: {time_fe}\n")
        f.write("Balancing methods: unbalanced reference, 1:1 random by repo, 1:1 nearest-neighbour by repo.\n\n")
        f.write(summary.to_string(index=False))
        f.write("\n")

    return summary


def main() -> None:
    default_ai_author_csv, default_enriched_csv, default_results_dir = _default_paths()

    parser = argparse.ArgumentParser(
        description="Balanced strict AI-author merge-latency analysis using enriched PR controls."
    )
    parser.add_argument("--ai-author-csv", type=Path, default=default_ai_author_csv)
    parser.add_argument("--enriched-csv", type=Path, default=default_enriched_csv)
    parser.add_argument("--results-dir", type=Path, default=default_results_dir)
    parser.add_argument(
        "--time-fe",
        choices=["year", "year_month"],
        default="year",
        help="Default is year because strict AI-author samples are small.",
    )
    args = parser.parse_args()

    print("Running strict AI-author balanced merge-latency analysis with enriched controls.")
    print(f"AI-author CSV: {args.ai_author_csv}")
    print(f"Enriched CSV: {args.enriched_csv}")
    print(f"Results dir: {args.results_dir}")
    print(f"Time FE: {args.time_fe}")

    prepared_csv = args.results_dir / "prepared_ai_author_dataset_with_enriched_controls.csv"
    df = build_analysis_dataset(args.ai_author_csv, args.enriched_csv, prepared_csv)

    # Audit: how many strict AI-author PRs and where.
    repo_balance_all = (
        df.groupby("repo")["AI_AUTHOR"]
        .agg(total="count", ai_author="sum")
        .assign(human=lambda x: x["total"] - x["ai_author"])
        .sort_values("ai_author", ascending=False)
    )
    args.results_dir.mkdir(parents=True, exist_ok=True)
    repo_balance_all.to_csv(args.results_dir / "overall_repo_balance.csv")

    print("\nOverall strict AI-author balance:")
    print(repo_balance_all.to_string())

    # Main analysis: all available AI-author PRs.
    all_summary = run_balanced_suite(
        df=df,
        out_dir=args.results_dir / "all_available_ai_author_prs",
        time_fe=args.time_fe,
    )

    # Secondary robustness: repository with the largest number of AI-author PRs.
    ai_counts = df.groupby("repo")["AI_AUTHOR"].sum().sort_values(ascending=False)
    highest_repo = ai_counts.index[0]
    highest_df = df[df["repo"] == highest_repo].copy()

    highest_summary = run_balanced_suite(
        df=highest_df,
        out_dir=args.results_dir / f"highest_ai_author_repo_only_{highest_repo}",
        time_fe=args.time_fe,
    )

    combined = pd.concat(
        [
            all_summary.assign(analysis_scope="all_available_ai_author_prs"),
            highest_summary.assign(analysis_scope=f"highest_ai_author_repo_only_{highest_repo}"),
        ],
        ignore_index=True,
    )
    combined.to_csv(args.results_dir / "combined_summary_table.csv", index=False)

    with open(args.results_dir / "README_results_summary.txt", "w", encoding="utf-8") as f:
        f.write("STRICT AI-AUTHOR BALANCED ANALYSIS WITH ENRICHED CONTROLS\n")
        f.write("========================================================\n\n")
        f.write("This analysis merges the strict AI-author dataset with the enriched combined PR dataset by repo + pr_number.\n")
        f.write("Therefore, patch_size and num_commits are available and included in the regression/matching.\n\n")
        f.write("Recommended interpretation:\n")
        f.write("- Treat the all-available AI-author analysis as the main analysis.\n")
        f.write("- Treat the highest-repository-only analysis as a scope sensitivity check.\n")
        f.write("- The nearest-neighbour matched sample is more meaningful than the random balanced sample.\n\n")
        f.write("Overall repo balance:\n")
        f.write(repo_balance_all.to_string())
        f.write("\n\nCombined model summary:\n")
        f.write(combined.to_string(index=False))
        f.write("\n")

    print("\nCombined summary:")
    print(combined.to_string(index=False))
    print(f"\nSaved results to: {args.results_dir}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
