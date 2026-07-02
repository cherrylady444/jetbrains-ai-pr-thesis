'''
Purpose
-------
This script collects merged pull requests from selected JetBrains GitHub
repositories for the yeras 2024-2026;
Each repo -> set of AI author logins present;
+ Labels each PR according to whether
its PR author is a known AI-related account for that specific repository;
-------
If the CSV already exists, the script loads it instead of calling GitHub again. To force a fresh GitHub collection, run:
FORCE_REFRESH=1 python3 24_26/pr_author_level/build_pr_author_ai_dataset.py
FORCE_REFRESH=1 python3 24_26/pr_author_level/build_pr_author_ai_dataset.py

Normal Run:
python3 24_26/pr_author_level/build_pr_author_ai_dataset.py

Requires:
    export GITHUB_TOKEN=your_token_here
'''


import os
import time
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
from pathlib import Path

TOKEN = os.getenv("GITHUB_TOKEN")

HEADERS = {
    "Accept": "application/vnd.github+json",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


REPO_AI_AUTHORS = {
    "kotlin": {"copilot"},
    "intellij-community": set(),
    "ideavim": {"jetbrains-junie[bot]", "claude[bot]", "copilot"},
    "Exposed": {"copilot", "jetbrains-junie[bot]"},
    "lets-plot": {"copilot"},
    "ktor": {"jetbrains-junie[bot]", "copilot"},
    "MPS": {"jetbrains-junie[bot]", "junie-agent", "claude[bot]"},
    "ring-ui": {"claude[bot]", "copilot"},
    "koog": {"copilot", "jetbrains-junie[bot]", "junie-eap[bot]"},
    "intellij-scala": {"claude[bot]", "copilot", "codex","junie-eap[bot]", "jetbrains-junie[bot]", "junie-agent"},
    "xodus-dnq": {"claude[bot]"},
    "kotlinconf-app": {"junie-eap[bot]", "jetbrains-junie[bot]", "junie-agent", "claude[bot]"},
    "lets-plot-kotlin": {"copilot"},
    "lincheck": {"junie-eap[bot]", "jetbrains-junie[bot]"},
    "Grammar-Kit": {"claude[bot]"},
    "skiko": {"copilot"},
    # I am not sure if these repos have any AI PRs, but we include them for completeness:
    "amper": {"claude[bot]", "copilot", "codex","junie-eap[bot]", "jetbrains-junie[bot]", "junie-agent"},
    "kotlin-web-site": {"claude[bot]", "copilot", "codex","junie-eap[bot]", "jetbrains-junie[bot]", "junie-agent"},
    "compose-hot-reload": {"claude[bot]", "copilot", "codex","junie-eap[bot]", "jetbrains-junie[bot]", "junie-agent"},
}

OWNER = "JetBrains"
REPOS = [
    "kotlin",
    "intellij-community",
    "ktor",
    "ideavim",
    "Exposed",
    "lets-plot",
    "MPS",
    "ring-ui",
    "koog",
    "intellij-scala",
    "xodus-dnq",
    "kotlinconf-app",
    "lets-plot-kotlin",
    "lincheck",
    "Grammar-Kit",
    "skiko",
    "amper",
    "kotlin-web-site",
    "compose-hot-reload",
]

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PR_ROWS_CSV = OUT_DIR / "ai_author_prs_2024_2026.csv"
PR_SUMMARY_CSV = OUT_DIR / "ai_author_pr_summary_2024_2026.csv"

# 🔴 Only prs AFTER Jan 1, 2024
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


def get_pull_list(owner, repo, state="closed", per_page=100, max_pages=100):
    rows = []
    for page in range(1, max_pages + 1):
        url = f"https://api.github.com/repos/{owner}/{repo}/pulls"
        params = {"state": state, "per_page": per_page, "page": page, "since": SINCE_DATE}
        r = github_get(url, params=params)
        batch = r.json()

        if not batch:
            break

        for pr in batch:
            rows.append({
                "repo": repo,
                "pr_number": pr["number"],
                "author": pr["user"]["login"] if pr.get("user") else None,
                "created_at": pr.get("created_at"),
                "closed_at": pr.get("closed_at"),
                "merged_at": pr.get("merged_at"),
                "state": pr.get("state"),
                "draft": pr.get("draft"),
                "html_url": pr.get("html_url"),
            })

        print(f"{repo}: page {page}, total PRs collected = {len(rows)}")
        time.sleep(0.5)

    return rows


def fetch_repo_rows(repo):
    print(f"\nCollecting PR list for {repo}")
    return get_pull_list(OWNER, repo, state="closed", per_page=100, max_pages=200)


def normalize_login(x):
    return str(x or "").lower().strip()


def is_ai_author(repo, author):
    author_norm = normalize_login(author)
    repo_authors = {
        normalize_login(a)
        for a in REPO_AI_AUTHORS.get(repo, set())
    }
    return int(author_norm in repo_authors)


def build_pr_author_dataset(force_refresh=False):
    if PR_ROWS_CSV.exists() and not force_refresh:
        print(f"Loading cached PR-author rows from {PR_ROWS_CSV}")
        df = pd.read_csv(PR_ROWS_CSV)
        return df

    all_rows = []

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(fetch_repo_rows, repo): repo for repo in REPOS}
        for future in as_completed(futures):
            repo = futures[future]
            try:
                all_rows.extend(future.result())
            except Exception as exc:
                print(f"Error fetching {repo}: {exc}")

    df = pd.DataFrame(all_rows)
    if df.empty:
        print("No PRs collected.")
        return df

    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")
    df = df[df["created_at"].dt.year.isin(YEAR_FILTER)].copy()

    # We want merged PRs only:
    df = df[pd.to_datetime(df["merged_at"], errors="coerce").notna()].copy()

    print("\nUnique PR authors per repo:")
    for repo, g in df.groupby("repo"):
        print(f"\n=== {repo} ===")
        print(g["author"].value_counts().head(50).to_string())

    df["ai_pr_author"] = df.apply(lambda row: is_ai_author(row["repo"], row["author"]), axis=1)

    df.to_csv(PR_ROWS_CSV, index=False)
    print(f"\nSaved PR-author rows to {PR_ROWS_CSV}")
    return df


def summarize_pr_author(df):
    summary = (
        df.groupby("repo")["ai_pr_author"]
        .agg(total_prs="count", ai_prs="sum")
        .reset_index()
    )
    summary["ai_pct"] = (summary["ai_prs"] / summary["total_prs"]) * 100.0
    summary.to_csv(PR_SUMMARY_CSV, index=False)
    print(f"Saved PR-author summary to {PR_SUMMARY_CSV}")
    print(summary.to_string(index=False))
    return summary


def main():
    force_refresh = os.getenv("FORCE_REFRESH", "0") == "1"
    df = build_pr_author_dataset(force_refresh=force_refresh)
    if df.empty:
        return
    summarize_pr_author(df)


if __name__ == "__main__":
    main()
