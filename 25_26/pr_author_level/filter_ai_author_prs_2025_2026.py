"""
Filter PR-author-level AI PR data from 2024-2026 to 2025-2026.

Expected location of this script:
    V6/25_26/pr_author_level/filter_ai_author_prs_2025_2026.py

Input file:
    V6/24_26/pr_author_level/data/ai_author_prs_2024_2026.csv

Output file:
    V6/25_26/pr_author_level/data/ai_author_prs_2025_2026.csv

Run with:
    python3 25_26/pr_author_level/filter_ai_author_prs_2025_2026.py
"""

from pathlib import Path
import pandas as pd


def main():
    # Script is expected to be inside:
    # V6/25_26/pr_author_level/
    current_dir = Path(__file__).resolve().parent

    # Go from:
    # V6/25_26/pr_author_level/
    # to:
    # V6/
    v6_dir = current_dir.parents[1]

    input_path = (
        v6_dir
        / "24_26"
        / "pr_author_level"
        / "data"
        / "ai_author_prs_2024_2026.csv"
    )

    output_dir = current_dir / "data"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / "ai_author_prs_2025_2026.csv"

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    df = pd.read_csv(input_path)

    required_columns = {"created_at"}
    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required column(s): {missing_columns}. "
            f"Available columns: {list(df.columns)}"
        )

    # Convert created_at to datetime.
    # utc=True safely handles both formats:
    # - 2026-05-21 06:24:44+00:00
    # - 2026-05-21T06:43:59Z
    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce", utc=True)

    invalid_dates = df["created_at"].isna().sum()

    if invalid_dates > 0:
        print(f"Warning: {invalid_dates} rows have invalid created_at dates and will be removed.")

    df = df.dropna(subset=["created_at"])

    # Keep only PRs created from 2025-01-01 onward.
    # Since the original dataset only goes until 2026, this gives 2025-2026.
    filtered_df = df[df["created_at"].dt.year.isin([2025, 2026])].copy()

    filtered_df.to_csv(output_path, index=False)

    print("Filtering complete.")
    print(f"Input file:  {input_path}")
    print(f"Output file: {output_path}")
    print()
    print(f"Original rows: {len(df)}")
    print(f"Filtered rows: {len(filtered_df)}")
    print()
    print("Rows per year:")
    print(filtered_df["created_at"].dt.year.value_counts().sort_index())

    if "ai_pr_author" in filtered_df.columns:
        print()
        print("AI PR author distribution:")
        print(filtered_df["ai_pr_author"].value_counts().sort_index())

    if "repo" in filtered_df.columns:
        print()
        print("Rows per repo:")
        print(filtered_df["repo"].value_counts().sort_values(ascending=False))


if __name__ == "__main__":
    main()