from __future__ import annotations
import argparse
from datetime import timedelta, timezone
from pathlib import Path
try:
    from scripts.common import build_evidence_index, normalize_domain, parse_timestamp, write_json
except ModuleNotFoundError:
    from common import build_evidence_index, normalize_domain, parse_timestamp, write_json

EVENT_SOURCES = {"browser_history.csv": "browser", "downloads.csv": "download", "network_logs.csv": "network"}


def comparable_time(value):
    parsed = parse_timestamp(value)
    if parsed and parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def event_domain(item):
    record = item["record"]
    source = item["source_file"]
    if source == "browser_history.csv":
        return normalize_domain(record.get("url"))
    if source == "downloads.csv":
        return normalize_domain(record.get("source_url"))
    if source == "network_logs.csv":
        return normalize_domain(record.get("domain"))
    return ""


def correlate(case_dir: Path, max_gap_minutes: int = 10) -> list[dict]:
    records = []
    for item in build_evidence_index(case_dir):
        if item["source_file"] not in EVENT_SOURCES:
            continue
        timestamp = comparable_time(item["record"].get("timestamp"))
        domain = event_domain(item)
        if timestamp and domain:
            records.append({**item, "source": EVENT_SOURCES[item["source_file"]],
                            "timestamp_dt": timestamp, "domain": domain})
    results = []
    max_gap = timedelta(minutes=max_gap_minutes)
    for index, left in enumerate(records):
        for right in records[index + 1:]:
            if left["source"] == right["source"] or left["domain"] != right["domain"]:
                continue
            delta = abs(left["timestamp_dt"] - right["timestamp_dt"])
            if delta <= max_gap:
                first, second = sorted((left, right), key=lambda x: (x["timestamp_dt"], x["evidence_id"]))
                results.append({
                    "correlation_id": f"COR-{len(results)+1:03d}",
                    "shared_domain": left["domain"],
                    "evidence_a": first["evidence_id"],
                    "source_a": first["source"],
                    "timestamp_a": first["record"].get("timestamp", ""),
                    "evidence_b": second["evidence_id"],
                    "source_b": second["source"],
                    "timestamp_b": second["record"].get("timestamp", ""),
                    "time_gap_seconds": int(delta.total_seconds()),
                    "rule": f"Same normalized domain appears in two different evidence sources within {max_gap_minutes} minutes.",
                    "interpretation": "A cross-source relationship worth examiner review; shared domain and temporal proximity do not independently prove malicious activity or causation.",
                })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Correlate events sharing a domain across evidence sources.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--window-minutes", type=int, default=10)
    args = parser.parse_args()
    results = correlate(Path(args.case), args.window_minutes)
    write_json(Path(args.out) / "correlations.json", results)
    print(f"Cross-source correlations={len(results)}")

if __name__ == "__main__":
    main()
