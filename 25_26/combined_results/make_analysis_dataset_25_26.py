# Normal Run:
# python3 25_26/combined_V2/make_analysis_dataset_25_26.py

import pandas as pd
import numpy as np
from pathlib import Path

BASE1 = Path("24_26/combined_V2/data_all_repos")
BASE2 = Path("25_26/combined_V2/data_all_repos")


INPUT = BASE1 / "all_repos_ai_assisted_prs_2024_2026.csv"
OUT_FILTERED = BASE2 / "all_repos_ai_assisted_prs_2025_2026_base.csv"

df = pd.read_csv(INPUT)

df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
df["merged_at"] = pd.to_datetime(df["merged_at"], errors="coerce", utc=True)

df = df[
    df["created_at"].dt.year.isin([2025, 2026])
].copy()

df.to_csv(OUT_FILTERED, index=False)

print("Saved:", OUT_FILTERED)
print("Rows:", len(df))
print("AI-assisted:", int(df["ai_assisted"].sum()))
print("Human:", int((df["ai_assisted"] == 0).sum()))
print(df.groupby("repo")["ai_assisted"].agg(["count", "sum"]))