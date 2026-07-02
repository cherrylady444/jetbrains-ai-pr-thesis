import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
OUT = BASE_DIR / "data_all_repos" / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"

if OUT.exists():
    df = pd.read_csv(OUT)
    error_col = df.get("github_api_error")
    if error_col is None:
        print("Column github_api_error not found")
    else:
        failed = df[error_col.fillna("").astype(str).str.strip().ne("")]
        print("total", len(df))
        print("failed", len(failed))
        cols = [c for c in ["repo", "pr_number", "html_url", "github_api_error", "github_fetched_at"] if c in df.columns]
        print(failed[cols].tail(30).to_string(index=False))
else:
    print(f"File not found: {OUT}")
