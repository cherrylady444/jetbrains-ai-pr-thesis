import os
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
OUT = BASE_DIR / "data_all_repos" / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"

# Defaults preserve the specific check I had done before.
# Override with: REPO=ideavim PR_NUMBER=123 python3 diagnostics/inspect_enriched_pr.py
REPO = os.getenv("REPO", "koog")
PR_NUMBER = os.getenv("PR_NUMBER", "1925")

if not OUT.exists():
    print(f"Error: {OUT} not found")
    raise SystemExit(1)

df = pd.read_csv(OUT)
row = df[(df["repo"] == REPO) & (df["pr_number"].astype(str) == str(PR_NUMBER))]
print(f"matches: {len(row)}")

if len(row) > 0:
    cols = [
        "repo", "pr_number", "html_url", "github_api_error", "github_fetched_at",
        "additions", "deletions", "patch_size", "num_commits", "changed_files"
    ]
    cols = [c for c in cols if c in df.columns]
    print(row[cols].to_string(index=False))
else:
    print("Row not found. Failed rows with errors:")
    if "github_api_error" in df.columns:
        failed = df[df["github_api_error"].notna() & (df["github_api_error"].astype(str).str.strip() != "")]
        cols = [c for c in ["repo", "pr_number", "github_api_error"] if c in failed.columns]
        print(failed[cols].to_string(index=False))
    else:
        print("Column github_api_error not found.")
