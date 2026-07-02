"""
build_combined_ai_assisted_pr_dataset.py
=====================================
Collects merged PRs across all JetBrains repositories and labels each PR as
AI-assisted using two criteria:

  Criterion 1 (ai_pr_author):
      The PR author login is a known AI account for that repo.

  Criterion 2 (ai_commit_level):
      At least one commit reachable from the PR (branch commits OR merge/squash
      commit) has an AI name in its author, committer, or Co-authored-by trailer.

  ai_assisted = ai_pr_author OR ai_commit_level  (union label used for analysis)

AI names per repo are intentionally scoped — only the AIs actually observed in
each repo are checked, to avoid false positives.

---- Resumability ----
Step 2 (commit fetching) is the most API-expensive step. The script tracks
every PR it has already processed in a separate progress file:

    data_all_repos/step2_progress.csv   ← one row per (repo, pr_number) done

On restart, already-processed PRs are skipped entirely. Commits collected so
far live in:

    data_all_repos/all_repos_pr_commit_links_2024_2026.csv

Both files are appended to on every single PR, so a Ctrl+C or rate-limit
exhaustion loses at most the PR currently being fetched.

---- Commands ----
Normal run (resumes automatically):
    python3 24_26/combined_results/build_combined_ai_assisted_pr_dataset.py

Force full re-collection from scratch (deletes all cache):
    FORCE_REFRESH=1 python3 24_26/combined_results/build_combined_ai_assisted_pr_dataset.py

Requires:
    export GITHUB_TOKEN=your_token_here
"""

import os
import re
import signal
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
TOKEN = os.getenv("GITHUB_TOKEN")
HEADERS = {"Accept": "application/vnd.github+json"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

# ---------------------------------------------------------------------------
# Date filter
# ---------------------------------------------------------------------------
SINCE_DATE = "2024-01-01T00:00:00Z"
YEAR_FILTER = {2024, 2025, 2026}

# ---------------------------------------------------------------------------
# Per-repo AI configuration
# ---------------------------------------------------------------------------
OWNER = "JetBrains"

REPO_CONFIG = {
    # ---- original six repos ------------------------------------------------
    "kotlin": {
        "pr_authors": {"jetbrains-junie[bot]", "copilot"},
        "commit_patterns": [r"copilot", r"jetbrains-junie", r"claude"],
    },
    "intellij-community": {
        "pr_authors": set(),
        "commit_patterns": [r"claude"],
    },
    "ideavim": {
        "pr_authors": {"jetbrains-junie[bot]", "claude[bot]", "copilot"},
        "commit_patterns": [r"jetbrains-junie", r"claude", r"copilot"],
    },
    "Exposed": {
        "pr_authors": {"copilot", "jetbrains-junie[bot]"},
        "commit_patterns": [r"copilot", r"jetbrains-junie", r"claude"],
    },
    "lets-plot": {
        "pr_authors": {"copilot"},
        "commit_patterns": [r"copilot", r"claude"],
    },
    "ktor": {
        "pr_authors": {"jetbrains-junie[bot]", "copilot"},
        "commit_patterns": [r"jetbrains-junie", r"copilot", r"claude"],
    },
    # ---- new repos ---------------------------------------------------------
    "MPS": {
        "pr_authors": {"jetbrains-junie[bot]"},
        "commit_patterns": [r"claude", r"jetbrains-junie"],
    },
    "ring-ui": {
        "pr_authors": set(),
        "commit_patterns": [r"claude", r"copilot"],
    },
    "koog": {
        "pr_authors": {"copilot", "jetbrains-junie[bot]"},
        "commit_patterns": [r"copilot", r"jetbrains-junie", r"claude"],
    },
    "intellij-scala": {
        "pr_authors": set(),
        "commit_patterns": [r"claude", r"copilot", r"codex", r"junie-eap", r"jetbrains-junie", r"junie-agent"],
    },
    "xodus-dnq": {
        "pr_authors": set(),
        "commit_patterns": [r"claude"],
    },
    "kotlinconf-app": {
        "pr_authors": {"junie-eap[bot]", "jetbrains-junie[bot]"},
        "commit_patterns": [r"jetbrains-junie", r"junie-eap", r"claude"],
    },
    "lets-plot-kotlin": {
        "pr_authors": set(),
        "commit_patterns": [r"copilot"],
    },
    "lincheck": {
        "pr_authors": {"junie-eap[bot]", "jetbrains-junie[bot]"},
        "commit_patterns": [r"jetbrains-junie", r"junie-eap"],
    },
    "Grammar-Kit": {
        "pr_authors": set(),
        "commit_patterns": [r"claude"],
    },
    "skiko": {
        "pr_authors": set(),
        "commit_patterns": [r"copilot"],
    },
    "amper": {
        "pr_authors": set(),
        "commit_patterns": [r"claude", r"jetbrains-junie"],
    },
    "kotlin-web-site": {
        "pr_authors": set(),
        "commit_patterns": [r"claude", r"jetbrains-junie"],
    },
    "compose-hot-reload": {
        "pr_authors": set(),
        "commit_patterns": [r"claude"],
    },
}

REPOS = list(REPO_CONFIG.keys())

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
OUT_DIR  = BASE_DIR / "data_all_repos"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PR_ROWS_CSV    = OUT_DIR / "all_repos_merged_prs_2024_2026.csv"
PR_COMMITS_CSV = OUT_DIR / "all_repos_pr_commit_links_2024_2026.csv"
PROGRESS_CSV   = OUT_DIR / "step2_progress.csv"          # tracks which PRs are done
FINAL_CSV      = OUT_DIR / "all_repos_ai_assisted_prs_2024_2026.csv"
SUMMARY_CSV    = OUT_DIR / "all_repos_ai_assisted_summary_2024_2026.csv"

# ---------------------------------------------------------------------------
# Graceful Ctrl+C handler
# ---------------------------------------------------------------------------
_interrupted = False

def _handle_sigint(sig, frame):
    global _interrupted
    if not _interrupted:
        print("\n\n[!] Ctrl+C caught — finishing current PR then saving. Press again to force-quit.")
        _interrupted = True
    else:
        print("\n[!] Force-quitting.")
        sys.exit(1)

signal.signal(signal.SIGINT, _handle_sigint)

# ---------------------------------------------------------------------------
# GitHub helper
# ---------------------------------------------------------------------------
def github_get(url, params=None, max_retries=5):
    for attempt in range(max_retries):
        r = requests.get(url, headers=HEADERS, params=params, timeout=60)
        remaining = r.headers.get("X-RateLimit-Remaining", "?")
        limit     = r.headers.get("X-RateLimit-Limit", "?")
        reset     = r.headers.get("X-RateLimit-Reset")
        print(f"  GET {r.url} -> {r.status_code} | remaining={remaining}/{limit}")

        # Hard rate-limit exhausted — wait for reset
        if r.status_code == 403 and str(remaining) == "0" and reset:
            wait = max(0, int(reset) - int(time.time()) + 5)
            print(f"  Rate limited — sleeping {wait}s")
            time.sleep(wait)
            continue

        # Nearly out of requests — warn loudly
        try:
            if int(remaining) <= 50:
                print(f"  WARNING: only {remaining} API requests remaining!")
        except (ValueError, TypeError):
            pass

        if r.status_code == 404:
            print(f"  404 — skipping {url}")
            return None

        r.raise_for_status()
        return r

    raise RuntimeError(f"GitHub request failed after {max_retries} retries: {url}")

# ---------------------------------------------------------------------------
# Step 1: collect merged PRs (repo-level cache — one CSV for all repos)
# ---------------------------------------------------------------------------
def fetch_merged_prs(repo):
    rows = []
    for page in range(1, 201):
        url    = f"https://api.github.com/repos/{OWNER}/{repo}/pulls"
        params = {"state": "closed", "per_page": 100, "page": page}
        r = github_get(url, params=params)
        if r is None:
            break
        batch = r.json()
        if not batch:
            break

        for pr in batch:
            created = pr.get("created_at", "")
            year    = int(created[:4]) if created else 0
            if year not in YEAR_FILTER:
                continue
            if not pr.get("merged_at"):
                continue
            rows.append({
                "repo":             repo,
                "pr_number":        pr["number"],
                "author":           (pr.get("user") or {}).get("login"),
                "created_at":       pr.get("created_at"),
                "merged_at":        pr.get("merged_at"),
                "closed_at":        pr.get("closed_at"),
                "merge_commit_sha": pr.get("merge_commit_sha"),
                "html_url":         pr.get("html_url"),
            })

        print(f"  [{repo}] page {page}: {len(rows)} merged PRs so far")
        time.sleep(0.3)

    return rows


def build_pr_dataset(force_refresh=False):
    if PR_ROWS_CSV.exists() and not force_refresh:
        print(f"Loading cached PR list from {PR_ROWS_CSV}")
        return pd.read_csv(PR_ROWS_CSV)

    print("\n=== Step 1: Collecting merged PRs ===")
    all_rows = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = {ex.submit(fetch_merged_prs, repo): repo for repo in REPOS}
        for fut in as_completed(futures):
            repo = futures[fut]
            try:
                all_rows.extend(fut.result())
            except Exception as exc:
                print(f"  ERROR {repo}: {exc}")

    df = pd.DataFrame(all_rows)
    df.to_csv(PR_ROWS_CSV, index=False)
    print(f"Saved {len(df)} merged PRs to {PR_ROWS_CSV}")
    return df

# ---------------------------------------------------------------------------
# Step 2: collect commits per PR  — fully resumable, saves after every PR
# ---------------------------------------------------------------------------
def _commit_identity(c):
    """Extract a single searchable string from a GitHub commit object."""
    author_name     = (c.get("commit", {}).get("author")    or {}).get("name",  "")
    author_email    = (c.get("commit", {}).get("author")    or {}).get("email", "")
    committer_name  = (c.get("commit", {}).get("committer") or {}).get("name",  "")
    committer_email = (c.get("commit", {}).get("committer") or {}).get("email", "")
    message         = (c.get("commit") or {}).get("message", "")
    return " | ".join([author_name, author_email, committer_name, committer_email, message])


def fetch_pr_commits(repo, pr_number):
    """Fetch all branch commits for a PR via /pulls/{pr}/commits."""
    results = []
    for page in range(1, 51):
        url    = f"https://api.github.com/repos/{OWNER}/{repo}/pulls/{pr_number}/commits"
        params = {"per_page": 100, "page": page}
        r = github_get(url, params=params)
        if r is None:
            break
        batch = r.json()
        if not batch:
            break
        for c in batch:
            results.append({
                "repo":      repo,
                "pr_number": pr_number,
                "sha":       c.get("sha"),
                "identity":  _commit_identity(c),
            })
        time.sleep(0.1)
    return results


def fetch_merge_commit(repo, pr_number, msha):
    """Fetch metadata for the merge/squash commit SHA directly."""
    url = f"https://api.github.com/repos/{OWNER}/{repo}/commits/{msha}"
    r   = github_get(url)
    if r is None:
        return None
    c = r.json()
    time.sleep(0.1)
    return {
        "repo":      repo,
        "pr_number": pr_number,
        "sha":       msha,
        "identity":  _commit_identity(c),
    }


def _load_progress():
    """Return set of (repo, pr_number) tuples already completed in Step 2."""
    if not PROGRESS_CSV.exists():
        return set()
    df = pd.read_csv(PROGRESS_CSV, dtype={"pr_number": int})
    return set(zip(df["repo"], df["pr_number"]))


def _append_rows(path, rows):
    """Append a list of dicts to a CSV, writing the header only if the file is new."""
    if not rows:
        return
    df = pd.DataFrame(rows)
    write_header = not path.exists()
    df.to_csv(path, mode="a", index=False, header=write_header)


def _mark_done(repo, pr_number):
    """Append one (repo, pr_number) line to the progress file."""
    write_header = not PROGRESS_CSV.exists()
    with open(PROGRESS_CSV, "a") as f:
        if write_header:
            f.write("repo,pr_number\n")
        f.write(f"{repo},{pr_number}\n")


def build_commit_dataset(pr_df, force_refresh=False):
    """
    Fetch commits for every PR and save results incrementally.

    - Resumes from wherever it stopped on the previous run.
    - Appends to PR_COMMITS_CSV after every single PR.
    - Writes the PR to PROGRESS_CSV so it won't be re-fetched.
    - Ctrl+C finishes the current PR, saves, then exits cleanly.
    """
    if force_refresh:
        # Wipe all step-2 state so we start fresh.
        for p in [PR_COMMITS_CSV, PROGRESS_CSV]:
            if p.exists():
                p.unlink()
                print(f"  Deleted {p} (force refresh)")

    done = _load_progress()
    remaining = pr_df[
        ~pd.Series(list(zip(pr_df["repo"], pr_df["pr_number"].astype(int)))).isin(done).values
    ].copy()

    total_prs = len(pr_df)
    done_count = len(done)

    if done_count > 0:
        print(f"\n=== Step 2: Resuming commit collection "
              f"({done_count}/{total_prs} PRs already done, "
              f"{len(remaining)} remaining) ===")
    else:
        print(f"\n=== Step 2: Collecting commits for {total_prs} PRs ===")

    def _fetch_commits_for_row(row_dict):
        """Worker function: fetch commit evidence for a single PR row."""
        repo = row_dict["repo"]
        pr_number = int(row_dict["pr_number"])
        msha = str(row_dict.get("merge_commit_sha") or "").strip()

        commit_rows = []
        commit_rows.extend(fetch_pr_commits(repo, pr_number))
        if msha and msha not in ("nan", "None", ""):
            merge_row = fetch_merge_commit(repo, pr_number, msha)
            if merge_row:
                commit_rows.append(merge_row)

        return repo, pr_number, commit_rows

    # Parallelize across PRs, but keep writes in the main thread.
    # NOTE: This can hit GitHub rate limits faster; tune COMMIT_WORKERS if needed.
    max_workers = int(os.getenv("COMMIT_WORKERS", "4"))
    max_in_flight = max_workers * 2

    remaining_rows = remaining.to_dict(orient="records")
    it = iter(remaining_rows)

    processed = 0
    errors = 0

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        in_flight = {}

        def _submit_next():
            if _interrupted:
                return False
            try:
                row_dict = next(it)
            except StopIteration:
                return False

            repo = row_dict["repo"]
            pr_number = int(row_dict["pr_number"])
            fut = ex.submit(_fetch_commits_for_row, row_dict)
            in_flight[fut] = (repo, pr_number)
            return True

        # Prime the queue
        for _ in range(max_in_flight):
            if not _submit_next():
                break

        while in_flight:
            if _interrupted:
                print(f"\n[!] Ctrl+C caught — stopping new PR scheduling; finishing in-flight PRs...")

            for fut in as_completed(list(in_flight.keys())):
                repo, pr_number = in_flight.pop(fut)
                position = done_count + processed + 1
                print(f"  [{repo}] PR #{pr_number}  ({position}/{total_prs})")

                commit_rows = []
                try:
                    repo2, pr_number2, commit_rows = fut.result()
                    repo = repo2
                    pr_number = pr_number2
                except Exception as exc:
                    errors += 1
                    print(f"    ERROR fetching commits for {repo}#{pr_number}: {exc}")
                    # Still mark as done so we don't retry a broken PR forever.
                    # The PR will have no commit rows, which is safe — it simply
                    # won't get the ai_commit_level flag from commit evidence.

                # --- Save immediately after each PR ---
                _append_rows(PR_COMMITS_CSV, commit_rows)
                _mark_done(repo, pr_number)
                processed += 1

                # Keep the pipeline full unless interrupted
                if not _interrupted:
                    _submit_next()

                # Break to re-enter as_completed with updated in_flight
                break

    if _interrupted:
        print(f"\n[!] Interrupted after {done_count + processed} PRs. Re-run to continue.")

    if errors:
        print(f"\n[!] Step 2 finished with {errors} PR(s) that errored (they were still marked done).")

    # Load the full accumulated commit CSV (includes runs from before)
    if PR_COMMITS_CSV.exists():
        commit_df = pd.read_csv(PR_COMMITS_CSV)
        print(f"\nLoaded {len(commit_df)} commit rows from {PR_COMMITS_CSV}")
    else:
        commit_df = pd.DataFrame(columns=["repo", "pr_number", "sha", "identity"])
        print("  No commit rows collected yet.")

    return commit_df

# ---------------------------------------------------------------------------
# Step 3: label PRs
# ---------------------------------------------------------------------------
def normalize(s):
    return str(s or "").lower().strip()


def is_ai_pr_author(repo, author):
    known = {normalize(a) for a in REPO_CONFIG.get(repo, {}).get("pr_authors", set())}
    return int(normalize(author) in known)


def build_repo_pattern(repo):
    fragments = REPO_CONFIG.get(repo, {}).get("commit_patterns", [])
    if not fragments:
        return None
    return re.compile("|".join(fragments), re.IGNORECASE)


def label_prs(pr_df, commit_df):
    print("\n=== Step 3: Labeling PRs ===")

    pr_df = pr_df.copy()
    pr_df["ai_pr_author"] = pr_df.apply(
        lambda r: is_ai_pr_author(r["repo"], r["author"]), axis=1
    )

    repo_patterns = {repo: build_repo_pattern(repo) for repo in REPOS}

    def commit_has_ai(repo, identity):
        pat = repo_patterns.get(repo)
        if pat is None:
            return False
        return bool(pat.search(str(identity)))

    commit_df = commit_df.copy()
    commit_df["ai_hit"] = commit_df.apply(
        lambda r: int(commit_has_ai(r["repo"], r["identity"])), axis=1
    )

    ai_commit_by_pr = (
        commit_df.groupby(["repo", "pr_number"])["ai_hit"]
        .max()
        .reset_index()
        .rename(columns={"ai_hit": "ai_commit_level"})
    )
    ai_commit_by_pr["pr_number"] = ai_commit_by_pr["pr_number"].astype(int)

    pr_df["pr_number"] = pr_df["pr_number"].astype(int)
    final = pr_df.merge(ai_commit_by_pr, on=["repo", "pr_number"], how="left")
    final["ai_commit_level"] = final["ai_commit_level"].fillna(0).astype(int)
    final["ai_assisted"]     = ((final["ai_pr_author"] == 1) | (final["ai_commit_level"] == 1)).astype(int)

    return final

# ---------------------------------------------------------------------------
# Step 4: summarise
# ---------------------------------------------------------------------------
def summarize(final):
    summary = (
        final.groupby("repo")
        .agg(
            total_prs   =("pr_number",       "count"),
            ai_pr_author=("ai_pr_author",    "sum"),
            ai_commit   =("ai_commit_level", "sum"),
            ai_assisted =("ai_assisted",     "sum"),
        )
        .reset_index()
    )
    summary["ai_assisted_pct"] = (summary["ai_assisted"] / summary["total_prs"] * 100).round(2)
    summary.to_csv(SUMMARY_CSV, index=False)
    print("\n=== SUMMARY ===")
    print(summary.to_string(index=False))
    print(f"\nSaved summary to {SUMMARY_CSV}")
    return summary

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    force_refresh = os.getenv("FORCE_REFRESH", "0") == "1"

    pr_df     = build_pr_dataset(force_refresh=force_refresh)
    commit_df = build_commit_dataset(pr_df, force_refresh=force_refresh)

    if _interrupted:
        # Partial run — still label and save what we have so far
        print("\n[!] Partial results below (not all PRs were processed).")

    final = label_prs(pr_df, commit_df)
    final.to_csv(FINAL_CSV, index=False)
    print(f"Saved labeled PRs to {FINAL_CSV}")

    summarize(final)

    if not _interrupted:
        print("\n✓ All done.")
    else:
        print("\n[!] Run again to continue where you left off.")


if __name__ == "__main__":
    main()