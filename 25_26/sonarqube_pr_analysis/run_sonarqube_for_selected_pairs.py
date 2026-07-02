#!/usr/bin/env python3
"""
Run PR-level SonarQube analysis for selected matched IdeaVim PR pairs.

This script is designed for the thesis workflow where IdeaVim has already been
cloned on the server and a local SonarQube instance is running.

Main idea:
  1. Read selected AI-vs-human matched PR pairs.
  2. For each PR, fetch and checkout the PR head.
  3. Identify analyzable changed source files relative to the repository default branch.
  4. Run SonarQube only on those changed files.
  5. Query SonarQube measures and save a PR-level result CSV.

Important:
  - Java files are excluded for consistency with the baseline scan.
  - The script expects SONAR_TOKEN to be set as an environment variable.
  - Use selected_10_ideavim_pairs.csv for the pilot or selected_64_ideavim_pairs.csv for the full run.

Example:
  export SONAR_TOKEN="your-token-here"
  python3 run_sonarqube_for_selected_pairs.py --repo ~/ideavim --sonar-url http://localhost:9000
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional


MEASURES = [
    "bugs",
    "vulnerabilities",
    "security_hotspots",
    "code_smells",
    "duplicated_lines_density",
    "ncloc",
    "reliability_rating",
    "security_rating",
    "sqale_rating",
]


@dataclass
class PRJob:
    pair_group: str
    pair_id: str
    pr_number: str
    treatment: str  # AI or HUMAN
    matched_pr: str
    reason: str


def run_command(
    command: List[str],
    cwd: Path,
    log_file: Optional[Path] = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a shell command safely and optionally write stdout/stderr to a log file."""
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("w", encoding="utf-8") as f:
            f.write("$ " + " ".join(command) + "\n\n")
            f.write(completed.stdout)

    if check and completed.returncode != 0:
        raise RuntimeError(
            f"Command failed with exit code {completed.returncode}: {' '.join(command)}\n"
            f"See log: {log_file if log_file else 'not written'}"
        )

    return completed


def read_jobs(pairs_csv: Path) -> List[PRJob]:
    jobs: List[PRJob] = []
    with pairs_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            jobs.append(
                PRJob(
                    pair_group=row["pair_group"],
                    pair_id=row["pair_id"],
                    pr_number=row["ai_pr"],
                    treatment="AI",
                    matched_pr=row["human_pr"],
                    reason=row["reason"],
                )
            )
            jobs.append(
                PRJob(
                    pair_group=row["pair_group"],
                    pair_id=row["pair_id"],
                    pr_number=row["human_pr"],
                    treatment="HUMAN",
                    matched_pr=row["ai_pr"],
                    reason=row["reason"],
                )
            )
    return jobs


def get_default_branch(repo: Path) -> str:
    result = run_command(["git", "remote", "show", "origin"], cwd=repo, check=True)
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith("HEAD branch:"):
            return line.split(":", 1)[1].strip()
    return "master"


def ensure_clean_repo(repo: Path) -> None:
    status = run_command(["git", "status", "--short"], cwd=repo, check=True).stdout.strip()
    if status:
        raise RuntimeError(
            "Repository is not clean. Run `git status --short` and decide whether to reset/stash changes first."
        )


def fix_gradlew_line_endings(repo: Path) -> None:
    gradlew = repo / "gradlew"
    if gradlew.exists():
        content = gradlew.read_bytes()
        if b"\r\n" in content:
            gradlew.write_bytes(content.replace(b"\r\n", b"\n"))
        gradlew.chmod(gradlew.stat().st_mode | 0o111)


def fetch_and_checkout_pr(repo: Path, pr_number: str, logs_dir: Path) -> None:
    branch_name = f"sonar-pr-{pr_number}"
    run_command(["git", "fetch", "origin", f"pull/{pr_number}/head:{branch_name}", "--force"], cwd=repo,
                log_file=logs_dir / f"pr_{pr_number}_fetch.log")
    run_command(["git", "checkout", branch_name], cwd=repo,
                log_file=logs_dir / f"pr_{pr_number}_checkout.log")
    fix_gradlew_line_endings(repo)


def changed_files(repo: Path, default_branch: str, pr_number: str, logs_dir: Path) -> List[str]:
    run_command(["git", "fetch", "origin", default_branch, "--force"], cwd=repo,
                log_file=logs_dir / f"pr_{pr_number}_fetch_default_branch.log")
    diff = run_command(
        ["git", "diff", "--name-only", f"origin/{default_branch}...HEAD"],
        cwd=repo,
        log_file=logs_dir / f"pr_{pr_number}_changed_files.log",
    ).stdout
    files = [line.strip() for line in diff.splitlines() if line.strip()]
    return files


def filter_analyzable_files(files: Iterable[str]) -> List[str]:
    """Keep analyzable Kotlin/Kotlin-script files in the checked-out PR state."""
    excluded_prefixes = (
        ".gradle/",
        ".idea/",
        "build/",
    )
    result = []
    for file in files:
        if file.startswith(excluded_prefixes):
            continue
        if file.endswith(".java"):
            continue
        if file.endswith((".kt", ".kts")):
            result.append(file)
    return result


def sonar_project_key(job: PRJob) -> str:
    return f"ideavim-pair-{job.pair_id}-{job.treatment.lower()}-pr-{job.pr_number}"


def run_sonar(
    repo: Path,
    job: PRJob,
    sonar_url: str,
    sonar_token: str,
    inclusions: List[str],
    logs_dir: Path,
) -> None:
    if not inclusions:
        raise RuntimeError("No analyzable source files found for this PR.")

    # Historical PR checkouts may not contain the Gradle SonarQube task.
    # Therefore, use the standalone Docker SonarScanner CLI.
    inclusions_value = ",".join(inclusions)
    project_key = sonar_project_key(job)
    project_name = f"IdeaVim pair {job.pair_id} {job.treatment} PR {job.pr_number}"

    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "host",
        "-v",
        f"{repo}:/usr/src",
        "sonarsource/sonar-scanner-cli",
        "sonar-scanner",
        f"-Dsonar.projectKey={project_key}",
        f"-Dsonar.projectName={project_name}",
        f"-Dsonar.host.url={sonar_url}",
        f"-Dsonar.token={sonar_token}",
        "-Dsonar.projectBaseDir=/usr/src",
        "-Dsonar.sources=.",
        f"-Dsonar.inclusions={inclusions_value}",
        "-Dsonar.exclusions=**/*.java",
    ]

    run_command(command, cwd=repo, log_file=logs_dir / f"pr_{job.pr_number}_sonar.log")


def query_sonar_measures(sonar_url: str, sonar_token: str, project_key: str) -> dict:
    metric_keys = ",".join(MEASURES)
    query = urllib.parse.urlencode({"component": project_key, "metricKeys": metric_keys})
    url = f"{sonar_url.rstrip('/')}/api/measures/component?{query}"

    request = urllib.request.Request(url)
    # SonarQube accepts token as basic auth username with empty password.
    auth_raw = f"{sonar_token}:".encode("utf-8")
    import base64

    request.add_header("Authorization", "Basic " + base64.b64encode(auth_raw).decode("ascii"))

    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))

    measures = {m["metric"]: m.get("value", "") for m in payload.get("component", {}).get("measures", [])}
    return measures


def write_csv(path: Path, rows: List[dict], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SonarQube on selected matched IdeaVim PR pairs.")
    parser.add_argument("--repo", required=True, help="Path to local IdeaVim repository, e.g. ~/ideavim")
    parser.add_argument("--pairs", default="selected_10_ideavim_pairs.csv", help="CSV with selected matched pairs")
    parser.add_argument("--sonar-url", default="http://localhost:9000", help="SonarQube URL")
    parser.add_argument("--results-dir", default="results", help="Output directory")
    parser.add_argument("--sleep-after-sonar", type=int, default=5, help="Seconds to wait before querying measures")
    args = parser.parse_args()

    repo = Path(args.repo).expanduser().resolve()
    pairs_csv = Path(args.pairs).resolve()
    results_dir = Path(args.results_dir).resolve()
    logs_dir = results_dir / "logs"
    sonar_token = os.environ.get("SONAR_TOKEN")

    if not sonar_token:
        print("ERROR: SONAR_TOKEN environment variable is not set.", file=sys.stderr)
        print("Set it with: export SONAR_TOKEN='your-token-here'", file=sys.stderr)
        return 1

    if not repo.exists():
        print(f"ERROR: repository path does not exist: {repo}", file=sys.stderr)
        return 1

    if not pairs_csv.exists():
        print(f"ERROR: pairs CSV not found: {pairs_csv}", file=sys.stderr)
        return 1

    ensure_clean_repo(repo)
    default_branch = get_default_branch(repo)
    print(f"Detected default branch: {default_branch}")

    jobs = read_jobs(pairs_csv)
    result_rows: List[dict] = []
    failure_rows: List[dict] = []

    original_ref = run_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo).stdout.strip()

    try:
        for index, job in enumerate(jobs, start=1):
            print(f"[{index}/{len(jobs)}] Processing pair {job.pair_id} {job.treatment} PR #{job.pr_number}")
            project_key = sonar_project_key(job)
            try:
                ensure_clean_repo(repo)
                fetch_and_checkout_pr(repo, job.pr_number, logs_dir)
                all_changed = changed_files(repo, default_branch, job.pr_number, logs_dir)
                inclusions = filter_analyzable_files(all_changed)

                run_sonar(repo, job, args.sonar_url, sonar_token, inclusions, logs_dir)
                time.sleep(args.sleep_after_sonar)
                measures = query_sonar_measures(args.sonar_url, sonar_token, project_key)

                row = {
                    "pair_group": job.pair_group,
                    "pair_id": job.pair_id,
                    "treatment": job.treatment,
                    "pr_number": job.pr_number,
                    "matched_pr": job.matched_pr,
                    "reason": job.reason,
                    "sonar_project_key": project_key,
                    "total_changed_files": len(all_changed),
                    "analyzed_source_files": len(inclusions),
                    "analyzed_files": ";".join(inclusions),
                }
                row.update({metric: measures.get(metric, "") for metric in MEASURES})
                result_rows.append(row)

            except Exception as exc:  # noqa: BLE001 - keep script resilient for batch runs
                print(f"  FAILED PR #{job.pr_number}: {exc}")
                failure_rows.append(
                    {
                        "pair_group": job.pair_group,
                        "pair_id": job.pair_id,
                        "treatment": job.treatment,
                        "pr_number": job.pr_number,
                        "matched_pr": job.matched_pr,
                        "sonar_project_key": project_key,
                        "error": str(exc),
                    }
                )
            finally:
                # Return to original branch and reset generated/line-ending changes before the next PR.
                run_command(["git", "checkout", original_ref], cwd=repo, check=False)
                run_command(["git", "reset", "--hard", "HEAD"], cwd=repo, check=False)
                run_command(["git", "clean", "-fd", "--", ".gradle", "build", ".intellijPlatform"], cwd=repo, check=False)

    finally:
        run_command(["git", "checkout", original_ref], cwd=repo, check=False)
        run_command(["git", "reset", "--hard", "HEAD"], cwd=repo, check=False)

    result_fields = [
        "pair_group",
        "pair_id",
        "treatment",
        "pr_number",
        "matched_pr",
        "reason",
        "sonar_project_key",
        "total_changed_files",
        "analyzed_source_files",
        "analyzed_files",
        *MEASURES,
    ]
    failure_fields = [
        "pair_group",
        "pair_id",
        "treatment",
        "pr_number",
        "matched_pr",
        "sonar_project_key",
        "error",
    ]

    write_csv(results_dir / "sonarqube_pr_level_results.csv", result_rows, result_fields)
    write_csv(results_dir / "sonarqube_pr_level_failures.csv", failure_rows, failure_fields)

    print(f"\nCompleted. Successful PR scans: {len(result_rows)}. Failed PR scans: {len(failure_rows)}.")
    print(f"Results: {results_dir / 'sonarqube_pr_level_results.csv'}")
    print(f"Failures: {results_dir / 'sonarqube_pr_level_failures.csv'}")
    print(f"Logs: {logs_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
