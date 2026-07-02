'''
Purpose
-------
This script collects commits from selected JetBrains GitHub repositories for the years
2024-2026;
It identifies commits that explicitly disclose AI involvement
through "Co-authored-by" trailers in the commit message.
-------

If the CSV already exists, the script loads it instead of calling GitHub again. To force a fresh GitHub collection, run:
FORCE_REFRESH=1 python3 24_26/commit_level/build_ai_coauthored_commit_dataset.py

FORCE_REFRESH=1 python3 24_26/commit_level/build_ai_coauthored_commit_dataset.py


Normal Run:
python3 24_26/commit_level/build_ai_coauthored_commit_dataset.py

Requires:
    export GITHUB_TOKEN=your_token_here
'''

import os
import requests
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
from pathlib import Path


TOKEN = os.getenv("GITHUB_TOKEN")

HEADERS = {
    "Accept": "application/vnd.github+json"
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

# Your repositories
OWNER = "JetBrains"
REPOS = [
    "kotlin",
    "intellij-community",
    "ktor",
    "ideavim",
    "Exposed",
    "lets-plot"
    # "compose-multiplatform": "JetBrains/compose-multiplatform",
    # "JetBrainsMono": "JetBrains/JetBrainsMono",
]

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

COMMIT_ROWS_CSV = OUT_DIR / "ai_coauthored_commits_2024_2026.csv"
COMMIT_SUMMARY_CSV = OUT_DIR / "ai_coauthored_commit_summary_2024_2026.csv"

# AI / bot patterns (case-insensitive)
AI_PATTERNS = [
    r"copilot",
    r"claude",
    r"jetbrains-junie"
    # r"dependabot",
    # r"github-actions",
    # r"intellij-monorepo-bot"
]

pattern = re.compile("|".join(AI_PATTERNS), re.IGNORECASE)
# 🔴 Only commits AFTER Jan 1, 2024
SINCE_DATE = "2024-01-01T00:00:00Z"
YEAR_FILTER = {2024, 2025, 2026}


def github_get(url, params=None):
    r = requests.get(url, headers=HEADERS, params=params)

    remaining = r.headers.get("X-RateLimit-Remaining")
    limit = r.headers.get("X-RateLimit-Limit")
    reset = r.headers.get("X-RateLimit-Reset")

    print(f"GET {r.url} -> {r.status_code} | remaining={remaining}/{limit} | reset={reset}")

    if r.status_code != 200:
        print(r.text)
    r.raise_for_status()
    return r


def get_commits_list(repo_full_name, max_pages=200):
    commits = []
    page = 1

    while page <= max_pages:
        url = f"https://api.github.com/repos/{repo_full_name}/commits"
        params = {"per_page": 100, "page": page, "since": SINCE_DATE}

        try:
            response = github_get(url, params=params)
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response else "unknown"
            print(f"Error fetching {repo_full_name}: {status_code}")
            break

        data = response.json()
        if not data:
            break

        commits.extend(data)
        page += 1

        time.sleep(0.2)  # rate limit safety

    return commits


def extract_ai_coauthored_commit_rows(repo_name, commits):
    rows = []

    for c in commits:
        message = c["commit"]["message"]

        # extract co-author lines
        coauthors = re.findall(r"Co-authored-by:\s*(.*)", message, re.IGNORECASE)

        matched_ai_names = []
        for author in coauthors:
            if pattern.search(author):
                matched_ai_names.append(author)

        if matched_ai_names:
            rows.append({
                "repo": repo_name,
                "sha": c.get("sha"),
                "commit_date": (c.get("commit") or {}).get("author", {}).get("date"),
                "html_url": c.get("html_url"),
                "ai_coauthored_commit": 1,
                "ai_names": " | ".join(sorted(set(matched_ai_names))),
                "commit_message_first_line": message.splitlines()[0] if message else "",
            })

    return rows


def fetch_repo_rows(repo):
    print(f"Processing {repo}...")
    commits = get_commits_list(f"{OWNER}/{repo}")
    return extract_ai_coauthored_commit_rows(repo, commits)


def build_commit_dataset(force_refresh=False):
    if COMMIT_ROWS_CSV.exists() and not force_refresh:
        print(f"Loading cached AI co-authored commits from {COMMIT_ROWS_CSV}")
        return pd.read_csv(COMMIT_ROWS_CSV)

    all_rows = []

    # Parallelize per repo: use a small thread pool (e.g., 3–5 workers) 
    # to fetch multiple repos at once while respecting rate limits.
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(fetch_repo_rows, repo): repo for repo in REPOS}
        for future in as_completed(futures):
            repo = futures[future]
            try:
                all_rows.extend(future.result())
            except Exception as exc:
                print(f"Error fetching {repo}: {exc}")

    commit_df = pd.DataFrame(all_rows)
    if commit_df.empty:
        commit_df = pd.DataFrame(columns=[
            "repo", "sha", "commit_date", "html_url", "ai_coauthored_commit",
            "ai_names", "commit_message_first_line"
        ])
    else:
        commit_df["commit_date"] = pd.to_datetime(commit_df["commit_date"], errors="coerce")
        commit_df = commit_df[commit_df["commit_date"].dt.year.isin(YEAR_FILTER)].copy()

    summary_df = (
        commit_df.groupby("repo")
        .agg(
            ai_coauthored_commits=("sha", "count"),
            ai_names=("ai_names", lambda x: ", ".join(sorted(set(" | ".join(x.dropna()).split(" | ")))))
        )
        .reset_index()
    )
    commit_df.to_csv(COMMIT_ROWS_CSV, index=False)
    summary_df.to_csv(COMMIT_SUMMARY_CSV, index=False)
    print(f"Saved AI co-authored commit rows to {COMMIT_ROWS_CSV}")
    print(f"Saved AI co-authored commit summary to {COMMIT_SUMMARY_CSV}")
    return commit_df


def main():
    force_refresh = os.getenv("FORCE_REFRESH", "0") == "1"
    commit_df = build_commit_dataset(force_refresh=force_refresh)

    print("\n=== RESULTS ===")
    if commit_df.empty:
        print("No AI co-authored commits found.")
        return

    summary = (
        commit_df.groupby("repo")
        .agg(
            ai_coauthored_commits=("sha", "count"),
            ai_names=("ai_names", lambda x: ", ".join(sorted(set(" | ".join(x.dropna()).split(" | ")))))
        )
        .reset_index()
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
