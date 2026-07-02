#!/usr/bin/env python3
"""
Enrich PR dataset with GitHub PR metadata for regression.

Adds (minimum required for modelling):
  - additions
  - deletions
  - patch_size  (additions + deletions)
  - num_commits

Also adds helpful controls/diagnostics (kept consistent with prior enrichment logic):
  - changed_files
  - comments
  - review_comments
  - maintainer_can_modify
  - draft
  - github_state
  - github_merged
  - github_mergeable_state
  - github_base_ref
  - github_head_ref
  - github_author_association
  - github_fetched_at
  - github_api_error

---- Resumability ----
This script mirrors the structure of the extractor scripts:
  - Writes one enriched row per PR to an output CSV (append mode)
  - Tracks completed PRs in a progress file (one row per (repo, pr_number))

On restart, already-processed PRs are skipped entirely.

---- Commands ----
Normal run (resumes automatically):
  python3 25_26/combined_results/regression/enrich_pr_metadata_for_regression.py

Force full re-collection from scratch (deletes output + progress):
  FORCE_REFRESH=1 python3 25_26/combined_results/regression/enrich_pr_metadata_for_regression.py

Requires:
  pip install requests pandas
  export GITHUB_TOKEN=your_token_here
"""

import os
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
TOKEN = os.getenv("GITHUB_TOKEN")
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "merge-latency-thesis-enrichment-script",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
OWNER = os.getenv("GITHUB_OWNER", "JetBrains")
SINCE_SLEEP_SECONDS = float(os.getenv("SLEEP_BETWEEN_CALLS", "0.05"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "5"))
ENRICH_WORKERS = int(os.getenv("ENRICH_WORKERS", "4"))

# ---------------------------------------------------------------------------
# Output paths (match extractor convention)
# Script is in: combined_results/regression/
# Data lives in: combined_results/data_all_repos/
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = BASE_DIR / "data_all_repos"
OUT_DIR.mkdir(parents=True, exist_ok=True)

INPUT_CSV = OUT_DIR / "all_repos_ai_assisted_prs_2025_2026_base.csv"
OUTPUT_CSV = OUT_DIR / "all_repos_ai_assisted_prs_2025_2026_enriched.csv"
PROGRESS_CSV = OUT_DIR / "enrichment_progress_2025_2026.csv"
AUDIT_TXT = OUTPUT_CSV.with_suffix(".audit.txt")

ADDED_COLUMNS = [
    "github_owner",
    "github_repo",
    "additions",
    "deletions",
    "patch_size",
    "num_commits",
    "changed_files",
    "comments",
    "review_comments",
    "maintainer_can_modify",
    "draft",
    "github_state",
    "github_merged",
    "github_mergeable_state",
    "github_base_ref",
    "github_head_ref",
    "github_author_association",
    "github_fetched_at",
    "github_api_error",
]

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

_thread_local = threading.local()


def _get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(HEADERS)
        _thread_local.session = session
    return session

def github_get(session: requests.Session, url: str, params=None, max_retries: int = MAX_RETRIES):
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries):
        try:
            r = session.get(url, params=params, timeout=60)
        except requests.exceptions.RequestException as exc:
            last_exc = exc
            wait = 2 ** attempt
            print(f"  Request error — retrying in {wait}s: {exc}")
            time.sleep(wait)
            continue

        remaining = r.headers.get("X-RateLimit-Remaining", "?")
        limit = r.headers.get("X-RateLimit-Limit", "?")
        reset = r.headers.get("X-RateLimit-Reset")
        print(f"  GET {r.url} -> {r.status_code} | remaining={remaining}/{limit}")

        # Hard rate-limit exhausted — wait for reset
        if r.status_code in (403, 429) and str(remaining) == "0" and reset:
            wait = max(0, int(reset) - int(time.time()) + 5)
            print(f"  Rate limited — sleeping {wait}s")
            time.sleep(wait)
            continue

        # Transient server errors
        if r.status_code in (500, 502, 503, 504):
            wait = 2 ** attempt
            print(f"  Server error {r.status_code} — retrying in {wait}s")
            time.sleep(wait)
            continue

        if r.status_code == 404:
            return None

        r.raise_for_status()
        return r

    raise RuntimeError(f"GitHub request failed after {max_retries} retries: {url}") from last_exc


def fetch_pr(owner: str, repo: str, pr_number: int, session: requests.Session):
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}"
    r = github_get(session, url)
    if r is None:
        return None
    return r.json()


def extract_fields_from_pr(pr_json: dict) -> dict:
    additions = pr_json.get("additions")
    deletions = pr_json.get("deletions")

    patch_size = None
    if additions is not None and deletions is not None:
        patch_size = (additions or 0) + (deletions or 0)

    return {
        "additions": additions,
        "deletions": deletions,
        "patch_size": patch_size,
        "num_commits": pr_json.get("commits"),
        "changed_files": pr_json.get("changed_files"),
        "comments": pr_json.get("comments"),
        "review_comments": pr_json.get("review_comments"),
        "maintainer_can_modify": pr_json.get("maintainer_can_modify"),
        "draft": pr_json.get("draft"),
        "github_state": pr_json.get("state"),
        "github_merged": pr_json.get("merged"),
        "github_mergeable_state": pr_json.get("mergeable_state"),
        "github_base_ref": (pr_json.get("base") or {}).get("ref"),
        "github_head_ref": (pr_json.get("head") or {}).get("ref"),
        "github_author_association": pr_json.get("author_association"),
        "github_fetched_at": datetime.now(timezone.utc).isoformat(),
        "github_api_error": "",
    }


def _load_progress(progress_csv: Path) -> set:
    if not progress_csv.exists():
        return set()
    df = pd.read_csv(progress_csv, dtype={"pr_number": int})
    return set(zip(df["repo"], df["pr_number"]))


def _mark_done(progress_csv: Path, repo: str, pr_number: int) -> None:
    write_header = not progress_csv.exists()
    with open(progress_csv, "a", encoding="utf-8") as f:
        if write_header:
            f.write("repo,pr_number\n")
        f.write(f"{repo},{pr_number}\n")


def _append_row(path: Path, row: dict) -> None:
    raise NotImplementedError("Use _append_row_with_schema")


def _append_row_with_schema(path: Path, row: dict, columns: list) -> None:
    """Append exactly one row using a fixed schema to avoid CSV misalignment."""
    df = pd.DataFrame([row]).reindex(columns=columns)
    write_header = not path.exists()
    df.to_csv(path, mode="a", index=False, header=write_header)


def main():
    if not TOKEN:
        raise SystemExit(
            "Missing GitHub token. Set it with:\n"
            "  export GITHUB_TOKEN='your_token_here'\n"
        )

    force_refresh = os.getenv("FORCE_REFRESH", "0") == "1"
    input_path = Path(os.getenv("INPUT_CSV", str(INPUT_CSV)))
    output_path = Path(os.getenv("OUTPUT_CSV", str(OUTPUT_CSV)))
    progress_path = Path(os.getenv("PROGRESS_CSV", str(PROGRESS_CSV)))
    audit_path = Path(os.getenv("AUDIT_TXT", str(output_path.with_suffix(".audit.txt"))))

    if force_refresh:
        for p in [output_path, progress_path, audit_path]:
            if p.exists():
                p.unlink()
                print(f"Deleted {p} (force refresh)")

    if not input_path.exists():
        raise SystemExit(f"Input file not found: {input_path}")

    input_df = pd.read_csv(input_path)
    if "repo" not in input_df.columns or "pr_number" not in input_df.columns:
        raise SystemExit("Input CSV must contain 'repo' and 'pr_number' columns.")

    # Fixed output schema: input columns + added columns (deduped)
    out_columns = list(input_df.columns)
    for col in ADDED_COLUMNS:
        if col not in out_columns:
            out_columns.append(col)

    done = _load_progress(progress_path)

    total = len(input_df)
    processed = 0
    skipped = 0
    failed = 0

    print(f"\n=== Enrichment: PR metadata (additions/deletions/patch_size/num_commits) ===")
    print(f"Owner: {OWNER}")
    print(f"Input: {input_path}")
    print(f"Output: {output_path}")
    print(f"Progress: {progress_path}")
    print(f"Rows: {total}\n")

    def _normalize_row(raw_row: Dict[str, Any]) -> Optional[Tuple[str, int]]:
        repo = str(raw_row.get("repo") or "").strip()
        pr_number_raw = raw_row.get("pr_number")
        if not repo or pd.isna(pr_number_raw):
            return None
        try:
            pr_number = int(pr_number_raw)
        except Exception:
            return None
        return repo, pr_number

    def _build_out_row(raw_row: Dict[str, Any], repo: str) -> Dict[str, Any]:
        out_row = {col: raw_row.get(col) for col in input_df.columns}
        for col in ADDED_COLUMNS:
            out_row[col] = pd.NA
        out_row["github_owner"] = OWNER
        out_row["github_repo"] = repo
        return out_row

    def _enrich_one(raw_row: Dict[str, Any]) -> Tuple[str, int, Dict[str, Any], bool]:
        """Worker: fetch PR JSON and fill added fields. Returns (repo, pr_number, out_row, had_exception)."""
        normalized = _normalize_row(raw_row)
        if normalized is None:
            return "", -1, {}, True
        repo, pr_number = normalized

        out_row = _build_out_row(raw_row, repo)
        had_exception = False

        try:
            session = _get_session()
            pr_json = fetch_pr(OWNER, repo, pr_number, session=session)
            if pr_json is None:
                out_row["github_fetched_at"] = datetime.now(timezone.utc).isoformat()
                out_row["github_api_error"] = "404"
            else:
                out_row.update(extract_fields_from_pr(pr_json))
        except Exception as exc:
            had_exception = True
            out_row["github_fetched_at"] = datetime.now(timezone.utc).isoformat()
            out_row["github_api_error"] = str(exc)

        if SINCE_SLEEP_SECONDS:
            time.sleep(SINCE_SLEEP_SECONDS)

        return repo, pr_number, out_row, had_exception

    # Build remaining worklist up-front (so skipped/failed counts match the old behavior).
    remaining_rows = []
    for _, r in input_df.iterrows():
        raw = r.to_dict()
        normalized = _normalize_row(raw)
        if normalized is None:
            failed += 1
            continue
        repo, pr_number = normalized
        if (repo, pr_number) in done:
            skipped += 1
            continue
        remaining_rows.append(raw)

    total_remaining = len(remaining_rows)
    if skipped:
        print(f"Resuming: {skipped}/{total} PRs already done; {total_remaining} remaining\n")

    max_workers = max(1, ENRICH_WORKERS)
    max_in_flight = max_workers * 2

    remaining_iter = iter(remaining_rows)
    processed_this_run = 0

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        in_flight = {}

        def _submit_next() -> bool:
            if _interrupted:
                return False
            try:
                raw_row = next(remaining_iter)
            except StopIteration:
                return False
            fut = ex.submit(_enrich_one, raw_row)
            in_flight[fut] = True
            return True

        for _ in range(min(max_in_flight, total_remaining)):
            if not _submit_next():
                break

        while in_flight:
            if _interrupted:
                print("\n[!] Ctrl+C caught — stopping new PR scheduling; finishing in-flight PRs...")

            for fut in as_completed(list(in_flight.keys())):
                in_flight.pop(fut, None)
                repo, pr_number, out_row, had_exception = fut.result()

                # (Should be unreachable; remaining_rows is pre-validated)
                if not repo or pr_number < 0 or not out_row:
                    failed += 1
                    break

                if (repo, pr_number) in done:
                    # Extremely unlikely race (duplicate in input); skip write.
                    skipped += 1
                else:
                    _append_row_with_schema(output_path, out_row, out_columns)
                    _mark_done(progress_path, repo, pr_number)
                    done.add((repo, pr_number))
                    processed += 1
                    processed_this_run += 1
                    if had_exception:
                        failed += 1

                if processed_this_run % 25 == 0:
                    print(f"[progress] processed={processed_this_run}, skipped={skipped}, failed={failed}")

                if not _interrupted:
                    _submit_next()

                # Break to re-enter as_completed with updated in_flight
                break

    # Audit report (lightweight)
    try:
        if output_path.exists():
            df_out = pd.read_csv(output_path)
            essential = ["additions", "deletions", "patch_size", "num_commits"]
            missing = df_out[essential].isna().sum()

            with open(audit_path, "w", encoding="utf-8") as f:
                f.write("GitHub PR enrichment audit\n")
                f.write("==========================\n\n")
                f.write(f"Input: {input_path}\n")
                f.write(f"Output: {output_path}\n")
                f.write(f"Owner: {OWNER}\n")
                f.write(f"Rows input: {total}\n")
                f.write(f"Rows output: {len(df_out)}\n")
                f.write(f"Processed this run: {processed}\n")
                f.write(f"Skipped (already done): {skipped}\n")
                f.write(f"Failed (this run): {failed}\n\n")
                f.write("Missing essential fields in output:\n")
                f.write(str(missing))
                f.write("\n")

        print(f"\n[done] Saved enriched CSV: {output_path}")
        print(f"[done] Progress file: {progress_path}")
        print(f"[done] Audit report: {audit_path}")
        if _interrupted:
            print("[!] Interrupted — re-run to continue where you left off.")

    except Exception as exc:
        print(f"[warn] Could not write audit report: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
