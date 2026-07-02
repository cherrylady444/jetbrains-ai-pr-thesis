"""
Create figures based on current data

Run from:
    V_Final/25_26/

Command:
    python3 V_Final/25_26/create_figures.py

Outputs:
    figures/
        01_data_pipeline.png
        02_ai_assisted_prs_by_repo.png
        03_ai_signal_composition.png
        04_monthly_ai_assisted_trend.png
        05_balancing_effect.png
        06_combined_ai_regression_effects.png
        07_split_ai_signal_regression_effects.png
        08_ai_author_all_vs_ideavim.png
        figure_notes.csv
"""

from pathlib import Path
import math
import textwrap

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


# ------------------------------------------------------------
# Paths
# ------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

ENRICHED_DATA = (
    BASE_DIR
    / "combined_results"
    / "data_all_repos"
    / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
)

REGRESSION_DATA = (
    BASE_DIR
    / "combined_results"
    / "regression"
    / "results"
    / "merge_latency_analysis_dataset.csv"
)

BALANCED_ALL9_SUMMARY = (
    BASE_DIR
    / "combined_results"
    / "regression"
    / "results"
    / "balanced_all9_repos"
    / "balanced_model_summary.csv"
)

SPLIT_AI_ALL9_SUMMARY = (
    BASE_DIR
    / "combined_results"
    / "regression"
    / "results"
    / "split_ai_balanced_all9_repos"
    / "balanced_model_summary.csv"
)

AI_AUTHOR_SUMMARY = (
    BASE_DIR
    / "pr_author_level"
    / "results"
    / "balanced_ai_author_2025_2026_with_enriched_controls"
    / "combined_summary_table.csv"
)

OUTPUT_DIR = BASE_DIR / "figures"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------
# General plotting helpers
# ------------------------------------------------------------

plt.rcParams.update(
    {
        "figure.dpi": 160,
        "savefig.dpi": 300,
        "font.size": 11,
        "axes.titlesize": 15,
        "axes.labelsize": 11,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "figure.titlesize": 16,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


def save_figure(fig, filename):
    output_path = OUTPUT_DIR / filename
    fig.tight_layout()
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved: {output_path}")


def clean_sample_name(value):
    mapping = {
        "00_unbalanced_reference": "Unbalanced",
        "01_balanced_1to1_by_repo_random": "Random 1:1 balanced",
        "02_matched_1to1_by_repo_nearest": "Nearest-neighbor matched",
    }
    return mapping.get(value, value)


def require_file(path):
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")


def percent_label(x):
    if pd.isna(x):
        return ""
    return f"{x:.1f}%"


# ------------------------------------------------------------
# Load data
# ------------------------------------------------------------

for path in [
    ENRICHED_DATA,
    REGRESSION_DATA,
    BALANCED_ALL9_SUMMARY,
    SPLIT_AI_ALL9_SUMMARY,
    AI_AUTHOR_SUMMARY,
]:
    require_file(path)

enriched = pd.read_csv(ENRICHED_DATA)
regression = pd.read_csv(REGRESSION_DATA)
balanced_all9 = pd.read_csv(BALANCED_ALL9_SUMMARY)
split_all9 = pd.read_csv(SPLIT_AI_ALL9_SUMMARY)
ai_author = pd.read_csv(AI_AUTHOR_SUMMARY)

# Make sure binary columns are numeric.
for df in [enriched, regression]:
    for col in ["ai_pr_author", "ai_commit_level", "ai_assisted", "AI"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)


# ------------------------------------------------------------
# 01. Data pipeline diagram
# ------------------------------------------------------------

def plot_data_pipeline():
    steps = [
        "GitHub PR data\n2025–2026",
        "Merged PRs only",
        "AI signal detection\nPR author + commit metadata",
        "Metadata enrichment\npatch size, commits,\nchanged files, comments",
        "Regression dataset\nmerge latency + controls",
        "Balancing / matching\nwithin repositories",
        "Regression results\ncombined + split AI signals",
    ]

    fig, ax = plt.subplots(figsize=(15, 3.8))
    ax.axis("off")

    x_positions = np.linspace(0.05, 0.95, len(steps))
    y = 0.55

    for i, (x, label) in enumerate(zip(x_positions, steps)):
        ax.text(
            x,
            y,
            label,
            ha="center",
            va="center",
            bbox=dict(boxstyle="round,pad=0.45", linewidth=1.2, facecolor="white"),
            transform=ax.transAxes,
        )

        if i < len(steps) - 1:
            ax.annotate(
                "",
                xy=(x_positions[i + 1] - 0.055, y),
                xytext=(x + 0.055, y),
                xycoords=ax.transAxes,
                arrowprops=dict(arrowstyle="->", linewidth=1.4),
            )

    ax.set_title("Thesis data pipeline")
    save_figure(fig, "01_data_pipeline.png")


# ------------------------------------------------------------
# 02. AI-assisted PRs by repository
# ------------------------------------------------------------

def plot_ai_assisted_prs_by_repo():
    repo_summary = (
        enriched.groupby("repo")
        .agg(
            total_prs=("pr_number", "count"),
            ai_assisted_prs=("ai_assisted", "sum"),
            ai_author_prs=("ai_pr_author", "sum"),
            ai_commit_level_prs=("ai_commit_level", "sum"),
        )
        .reset_index()
    )

    repo_summary["ai_share_percent"] = (
        repo_summary["ai_assisted_prs"] / repo_summary["total_prs"] * 100
    )

    repo_summary = repo_summary.sort_values(
        ["ai_assisted_prs", "ai_share_percent"], ascending=[True, True]
    )

    fig_height = max(5, 0.36 * len(repo_summary))
    fig, ax = plt.subplots(figsize=(10, fig_height))

    ax.barh(repo_summary["repo"], repo_summary["ai_assisted_prs"])

    for i, row in enumerate(repo_summary.itertuples()):
        ax.text(
            row.ai_assisted_prs + 0.5,
            i,
            f"{int(row.ai_assisted_prs)} / {int(row.total_prs)} ({row.ai_share_percent:.1f}%)",
            va="center",
            fontsize=8,
        )

    ax.set_title("AI-assisted PRs by repository, 2025–2026")
    ax.set_xlabel("Number of AI-assisted PRs")
    ax.set_ylabel("Repository")

    save_figure(fig, "02_ai_assisted_prs_by_repo.png")


# ------------------------------------------------------------
# 03. AI signal composition
# ------------------------------------------------------------

def classify_signal(row):
    if row["ai_pr_author"] == 1 and row["ai_commit_level"] == 1:
        return "Both AI-author and commit-level"
    if row["ai_pr_author"] == 1:
        return "AI-author only"
    if row["ai_commit_level"] == 1:
        return "Commit-level only"
    return "No traceable AI signal"


def plot_ai_signal_composition():
    temp = enriched.copy()
    temp["signal_category"] = temp.apply(classify_signal, axis=1)

    order = [
        "No traceable AI signal",
        "Commit-level only",
        "AI-author only",
        "Both AI-author and commit-level",
    ]

    counts = (
        temp["signal_category"]
        .value_counts()
        .reindex(order)
        .fillna(0)
        .astype(int)
        .reset_index()
    )
    counts.columns = ["signal_category", "count"]
    counts["percent"] = counts["count"] / counts["count"].sum() * 100

    fig, ax = plt.subplots(figsize=(10, 5.4))
    bars = ax.bar(counts["signal_category"], counts["count"])

    for bar, pct in zip(bars, counts["percent"]):
        height = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            height,
            f"{int(height)}\n({pct:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=9,
        )

    ax.set_title("Composition of AI detection signals")
    ax.set_ylabel("Number of PRs")
    ax.set_xlabel("Signal category")
    ax.tick_params(axis="x", rotation=20)

    save_figure(fig, "03_ai_signal_composition.png")


# ------------------------------------------------------------
# 04. Monthly AI-assisted trend
# ------------------------------------------------------------

def plot_monthly_ai_assisted_trend():
    temp = enriched.copy()
    temp["created_at"] = pd.to_datetime(temp["created_at"], errors="coerce", utc=True)
    temp = temp.dropna(subset=["created_at"])
    temp["year_month"] = temp["created_at"].dt.to_period("M").astype(str)

    monthly = (
        temp.groupby("year_month")
        .agg(
            total_prs=("pr_number", "count"),
            ai_assisted_prs=("ai_assisted", "sum"),
        )
        .reset_index()
        .sort_values("year_month")
    )
    monthly["ai_share_percent"] = monthly["ai_assisted_prs"] / monthly["total_prs"] * 100

    fig, ax1 = plt.subplots(figsize=(11, 5.5))

    ax1.plot(
        monthly["year_month"],
        monthly["ai_assisted_prs"],
        marker="o",
        linewidth=2,
        label="AI-assisted PRs",
    )
    ax1.set_ylabel("AI-assisted PR count")
    ax1.set_xlabel("Month")
    ax1.tick_params(axis="x", rotation=45)

    ax2 = ax1.twinx()
    ax2.plot(
        monthly["year_month"],
        monthly["ai_share_percent"],
        marker="s",
        linestyle="--",
        linewidth=1.6,
        label="AI-assisted share",
    )
    ax2.set_ylabel("AI-assisted share (%)")

    lines_1, labels_1 = ax1.get_legend_handles_labels()
    lines_2, labels_2 = ax2.get_legend_handles_labels()
    ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc="upper left")

    ax1.set_title("Monthly trend of traceable AI-assisted PRs")

    save_figure(fig, "04_monthly_ai_assisted_trend.png")


# ------------------------------------------------------------
# 05. Balancing effect
# ------------------------------------------------------------

def plot_balancing_effect():
    temp = balanced_all9.copy()
    temp["sample_clean"] = temp["sample"].apply(clean_sample_name)

    x = np.arange(len(temp))
    width = 0.38

    fig, ax = plt.subplots(figsize=(10, 5.5))

    bars_ai = ax.bar(x - width / 2, temp["ai_rows"], width, label="AI-assisted PRs")
    bars_human = ax.bar(x + width / 2, temp["human_rows"], width, label="Human PRs")

    for bars in [bars_ai, bars_human]:
        for bar in bars:
            height = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                height,
                f"{int(height)}",
                ha="center",
                va="bottom",
                fontsize=9,
            )

    ax.set_title("Effect of balancing and matching on sample composition")
    ax.set_ylabel("Number of PRs")
    ax.set_xlabel("Analysis sample")
    ax.set_xticks(x)
    ax.set_xticklabels(temp["sample_clean"], rotation=15, ha="right")
    ax.legend()

    save_figure(fig, "05_balancing_effect.png")


# ------------------------------------------------------------
# 06. Combined AI regression effects
# ------------------------------------------------------------

def plot_combined_ai_regression_effects():
    temp = balanced_all9.copy()
    temp["sample_clean"] = temp["sample"].apply(clean_sample_name)

    y = np.arange(len(temp))
    effects = temp["ai_percent_effect"]
    ci_low = temp["ai_percent_ci_low"]
    ci_high = temp["ai_percent_ci_high"]

    lower_err = effects - ci_low
    upper_err = ci_high - effects

    fig, ax = plt.subplots(figsize=(10, 5.5))

    ax.errorbar(
        effects,
        y,
        xerr=[lower_err, upper_err],
        fmt="o",
        capsize=5,
        linewidth=1.4,
    )

    ax.axvline(0, linestyle="--", linewidth=1)
    ax.set_yticks(y)
    ax.set_yticklabels(temp["sample_clean"])
    ax.set_xlabel("Estimated effect on merge latency (%)")
    ax.set_title("Combined AI-assisted PR effect on merge latency")

    for i, row in temp.iterrows():
        ax.text(
            row["ai_percent_ci_high"] + 3,
            y[i],
            f"effect={row['ai_percent_effect']:.1f}%, p={row['ai_p_value']:.3f}",
            va="center",
            fontsize=8,
        )

    save_figure(fig, "06_combined_ai_regression_effects.png")


# ------------------------------------------------------------
# 07. Split AI signal regression effects
# ------------------------------------------------------------

def plot_split_ai_signal_regression_effects():
    temp = split_all9.copy()
    temp["sample_clean"] = temp["sample"].apply(clean_sample_name)

    rows = []

    for _, row in temp.iterrows():
        rows.append(
            {
                "sample": row["sample_clean"],
                "signal": "AI-author",
                "effect": row["ai_pr_author_percent_effect"],
                "ci_low": row["ai_pr_author_percent_ci_low"],
                "ci_high": row["ai_pr_author_percent_ci_high"],
                "p_value": row["ai_pr_author_p_value"],
            }
        )
        rows.append(
            {
                "sample": row["sample_clean"],
                "signal": "Commit-level AI",
                "effect": row["ai_commit_level_percent_effect"],
                "ci_low": row["ai_commit_level_percent_ci_low"],
                "ci_high": row["ai_commit_level_percent_ci_high"],
                "p_value": row["ai_commit_level_p_value"],
            }
        )

    long_df = pd.DataFrame(rows)

    samples = temp["sample_clean"].tolist()
    y_base = np.arange(len(samples))
    offset = 0.16

    fig, ax = plt.subplots(figsize=(11, 6))

    for signal, marker, y_shift in [
        ("AI-author", "o", -offset),
        ("Commit-level AI", "s", offset),
    ]:
        signal_df = long_df[long_df["signal"] == signal].copy()
        y = y_base + y_shift

        effects = signal_df["effect"]
        lower_err = effects - signal_df["ci_low"]
        upper_err = signal_df["ci_high"] - effects

        ax.errorbar(
            effects,
            y,
            xerr=[lower_err, upper_err],
            fmt=marker,
            capsize=5,
            linewidth=1.4,
            label=signal,
        )

    ax.axvline(0, linestyle="--", linewidth=1)
    ax.set_yticks(y_base)
    ax.set_yticklabels(samples)
    ax.set_xlabel("Estimated effect on merge latency (%)")
    ax.set_title("Split AI signal effects on merge latency")
    ax.legend()

    save_figure(fig, "07_split_ai_signal_regression_effects.png")


# ------------------------------------------------------------
# 08. AI-author all repos vs ideavim
# ------------------------------------------------------------

def plot_ai_author_all_vs_ideavim():
    temp = ai_author.copy()
    temp = temp[temp["sample"] == "02_matched_1to1_by_repo_nearest"].copy()

    scope_labels = {
        "all_available_ai_author_prs": "All available AI-author PRs",
        "highest_ai_author_repo_only_ideavim": "ideavim only",
    }

    temp["scope_clean"] = temp["analysis_scope"].map(scope_labels).fillna(temp["analysis_scope"])
    temp = temp.sort_values("ai_author_percent_effect")

    y = np.arange(len(temp))

    effects = temp["ai_author_percent_effect"]
    lower_err = effects - temp["ai_author_percent_ci_low"]
    upper_err = temp["ai_author_percent_ci_high"] - effects

    fig, ax = plt.subplots(figsize=(10, 4.8))

    ax.errorbar(
        effects,
        y,
        xerr=[lower_err, upper_err],
        fmt="o",
        capsize=5,
        linewidth=1.5,
    )

    ax.axvline(0, linestyle="--", linewidth=1)
    ax.set_yticks(y)
    ax.set_yticklabels(temp["scope_clean"])
    ax.set_xlabel("Estimated effect on merge latency (%)")
    ax.set_title("Strict AI-author effect: all repositories vs ideavim")

    for i, row in temp.iterrows():
        ax.text(
            row["ai_author_percent_ci_high"] + 5,
            list(temp.index).index(i),
            f"effect={row['ai_author_percent_effect']:.1f}%, p={row['ai_author_p_value']:.3f}",
            va="center",
            fontsize=8,
        )

    save_figure(fig, "08_ai_author_all_vs_ideavim.png")


# ------------------------------------------------------------
# Notes file for presentation usage
# ------------------------------------------------------------

def write_notes_file():
    notes = [
        {
            "figure": "01_data_pipeline.png",
            "use_in_slide": "Methodology",
            "message": "Shows the full reproducible pipeline from GitHub PRs to regression results.",
        },
        {
            "figure": "02_ai_assisted_prs_by_repo.png",
            "use_in_slide": "Data scope / AI distribution",
            "message": "Shows that AI-assisted PRs are concentrated in specific repositories.",
        },
        {
            "figure": "03_ai_signal_composition.png",
            "use_in_slide": "AI detection logic",
            "message": "Explains how PRs are classified through AI-author and/or commit-level evidence.",
        },
        {
            "figure": "04_monthly_ai_assisted_trend.png",
            "use_in_slide": "Motivation / data overview",
            "message": "Shows how traceable AI-assisted PRs appear over time in the final 2025–2026 window.",
        },
        {
            "figure": "05_balancing_effect.png",
            "use_in_slide": "Balancing and matching",
            "message": "Shows why balancing is needed and how matching creates equal AI/human samples.",
        },
        {
            "figure": "06_combined_ai_regression_effects.png",
            "use_in_slide": "Main regression results",
            "message": "Shows that the combined AI effect is not statistically robust.",
        },
        {
            "figure": "07_split_ai_signal_regression_effects.png",
            "use_in_slide": "Split AI signal results",
            "message": "Shows that AI-author and commit-level AI signals behave differently.",
        },
        {
            "figure": "08_ai_author_all_vs_ideavim.png",
            "use_in_slide": "Strict AI-author / ideavim result",
            "message": "Shows the stronger repository-specific ideavim AI-author effect.",
        },
    ]

    notes_df = pd.DataFrame(notes)
    output_path = OUTPUT_DIR / "figure_notes.csv"
    notes_df.to_csv(output_path, index=False)
    print(f"Saved: {output_path}")


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():
    plot_data_pipeline()
    plot_ai_assisted_prs_by_repo()
    plot_ai_signal_composition()
    plot_monthly_ai_assisted_trend()
    plot_balancing_effect()
    plot_combined_ai_regression_effects()
    plot_split_ai_signal_regression_effects()
    plot_ai_author_all_vs_ideavim()
    write_notes_file()

    print("\nDone. Figures created in:")
    print(OUTPUT_DIR)


if __name__ == "__main__":
    main()