from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
try:
    from scripts.common import read_csv_records, write_json
except ModuleNotFoundError:
    from common import read_csv_records, write_json

CATEGORIES = {
    "security": ["password", "2fa", "security", "antivirus", "hash", "download"],
    "phishing_related": ["verify", "verification", "login", "account", "bank"],
    "recovery": ["reset", "recover", "support"],
    "research": ["guide", "how to", "tutorial", "analysis"],
}


def classify(title: str, url: str) -> list[str]:
    text = (title + " " + url).lower()
    hits = [category for category, words in CATEGORIES.items() if any(word in text for word in words)]
    return hits or ["uncategorized"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Categorize browser records with transparent keyword rules.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    rows = read_csv_records(Path(args.case) / "browser_history.csv")
    counts = Counter(); evidence = []
    for number, row in enumerate(rows, start=2):
        categories = classify(row.get("title", ""), row.get("url", ""))
        counts.update(categories)
        evidence.append({"evidence_id": f"E-BROWSER-{number-1:03d}", **row, "categories": categories})
    report = {"method": "Keyword-based categorization", "category_counts": dict(counts), "evidence": evidence,
              "caution": "Categories are navigation clues, not proof of intent, identity, compromise or user behavior."}
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    write_json(out / "browser_profile.json", report)
    lines = ["# Browser History Categorization", "", "Method: transparent keyword matching (not a psychological profile or AI diagnosis).", "", "## Category counts"]
    lines += [f"- {key}: {value}" for key, value in sorted(counts.items())]
    lines += ["", "## Examiner caution", report["caution"]]
    (out / "browser_profile.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Browser records categorized={len(evidence)}")

if __name__ == "__main__":
    main()
