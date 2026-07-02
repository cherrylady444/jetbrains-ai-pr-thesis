import csv
from statistics import mean, median
from pathlib import Path


INPUT_FILE = Path("results_full_64/sonarqube_pr_level_results.csv")
OUTPUT_FILE = Path("results_full_64/sonarqube_pr_level_results_with_normalized_smells.csv")
SUMMARY_FILE = Path("results_full_64/sonarqube_normalized_summary.csv")


def safe_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Input file not found: {INPUT_FILE}")

    rows = []

    with INPUT_FILE.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames is None:
            raise ValueError("Input CSV has no header.")

        fieldnames = list(reader.fieldnames)

        if "code_smells_per_100_loc" not in fieldnames:
            fieldnames.append("code_smells_per_100_loc")

        for row in reader:
            code_smells = safe_float(row.get("code_smells")) or 0.0
            ncloc = safe_float(row.get("ncloc")) or 0.0

            if ncloc > 0:
                row["code_smells_per_100_loc"] = round((code_smells / ncloc) * 100, 3)
            else:
                row["code_smells_per_100_loc"] = ""

            rows.append(row)

    with OUTPUT_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    groups = {}
    for row in rows:
        treatment = row.get("treatment", "")
        groups.setdefault(treatment, []).append(row)

    summary_rows = []

    for treatment, group_rows in sorted(groups.items()):
        raw_smells = [
            safe_float(r.get("code_smells"))
            for r in group_rows
            if safe_float(r.get("code_smells")) is not None
        ]

        normalized_smells = [
            safe_float(r.get("code_smells_per_100_loc"))
            for r in group_rows
            if safe_float(r.get("code_smells_per_100_loc")) is not None
        ]

        ncloc_values = [
            safe_float(r.get("ncloc"))
            for r in group_rows
            if safe_float(r.get("ncloc")) is not None
        ]

        summary_rows.append({
            "treatment": treatment,
            "analyzable_prs": len(group_rows),
            "mean_code_smells": round(mean(raw_smells), 3) if raw_smells else "",
            "median_code_smells": round(median(raw_smells), 3) if raw_smells else "",
            "mean_code_smells_per_100_loc": round(mean(normalized_smells), 3) if normalized_smells else "",
            "median_code_smells_per_100_loc": round(median(normalized_smells), 3) if normalized_smells else "",
            "mean_ncloc": round(mean(ncloc_values), 3) if ncloc_values else "",
            "median_ncloc": round(median(ncloc_values), 3) if ncloc_values else "",
        })

    summary_fieldnames = [
        "treatment",
        "analyzable_prs",
        "mean_code_smells",
        "median_code_smells",
        "mean_code_smells_per_100_loc",
        "median_code_smells_per_100_loc",
        "mean_ncloc",
        "median_ncloc",
    ]

    with SUMMARY_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=summary_fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    print("Created:")
    print(OUTPUT_FILE)
    print(SUMMARY_FILE)
    print()
    print("Summary:")
    for row in summary_rows:
        print(row)


if __name__ == "__main__":
    main()
