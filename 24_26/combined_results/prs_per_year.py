# Normal Run
# python3 24_26/combined_results/prs_per_year.py
from pathlib import Path
import pandas as pd

_SCRIPT_DIR = Path(__file__).resolve().parent
_DEFAULT_CSV = _SCRIPT_DIR / "data_all_repos" / "all_repos_ai_assisted_prs_2024_2026.csv"
_FALLBACK_CSV = Path("data_all_repos") / "all_repos_ai_assisted_prs_2024_2026.csv"

csv_path = _DEFAULT_CSV if _DEFAULT_CSV.exists() else _FALLBACK_CSV
if not csv_path.exists():
    raise FileNotFoundError(
        "Could not find input CSV. Tried:\n"
        f"- { _DEFAULT_CSV } (relative to script)\n"
        f"- { _FALLBACK_CSV.resolve() } (relative to current working directory)"
    )

df = pd.read_csv(csv_path)

df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")
df["year"] = df["created_at"].dt.year

year_summary = (
    df.groupby("year")
      .agg(
          total_prs=("pr_number", "count"),
          ai_prs=("ai_assisted", "sum")
      )
      .reset_index()
)

year_summary["ai_pct"] = (
    year_summary["ai_prs"] / year_summary["total_prs"] * 100
).round(2)

print(year_summary)