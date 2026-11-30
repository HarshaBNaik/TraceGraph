from __future__ import annotations
import argparse
from datetime import datetime
from pathlib import Path
try:
    from scripts.common import build_evidence_index, parse_timestamp, write_json
except ModuleNotFoundError:
    from common import build_evidence_index, parse_timestamp, write_json

SOURCE_LABELS = {
    "browser_history.csv": "Browser",
    "downloads.csv": "Download",
    "network_logs.csv": "Network",
}


def build_timeline(case_dir: Path) -> list[dict]:
    events = []
    for item in build_evidence_index(case_dir):
        source = item["source_file"]
        if source not in SOURCE_LABELS:
            continue
        record = item["record"]
        raw_ts = record.get("timestamp", "")
        parsed = parse_timestamp(raw_ts)
        events.append({
            "event_id": f"EVT-{len(events)+1:03d}",
            "evidence_id": item["evidence_id"],
            "timestamp": raw_ts,
            "parsed_timestamp": parsed.isoformat() if parsed else None,
            "timestamp_valid": parsed is not None,
            "source": SOURCE_LABELS[source],
            "source_file": source,
            "row_number": item["row_number"],
            "details": record,
        })
    # Invalid timestamps are kept at the end, never silently discarded.
    events.sort(key=lambda e: (parse_timestamp(e["parsed_timestamp"]) is None, parse_timestamp(e["parsed_timestamp"]) or datetime.max, e["evidence_id"]))
    for idx, event in enumerate(events, start=1):
        event["event_id"] = f"EVT-{idx:03d}"
    return events


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge supported evidence sources into a chronological timeline.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out); out_dir.mkdir(parents=True, exist_ok=True)
    events = build_timeline(Path(args.case))
    write_json(out_dir / "timeline.json", events)
    lines = ["# TraceGraph Unified Evidence Timeline", "", "| Event | Timestamp | Source | Evidence ID | Description |", "|---|---|---|---|---|"]
    for event in events:
        details = event["details"]
        description = details.get("title") or details.get("filename") or details.get("domain") or details.get("text", "Evidence event")
        lines.append(f"| {event['event_id']} | {event['timestamp'] or 'Missing'} | {event['source']} | {event['evidence_id']} | {description} |")
    invalid = sum(not e["timestamp_valid"] for e in events)
    lines += ["", f"Total events: **{len(events)}**. Events with invalid/missing timestamps retained: **{invalid}**.",
              "", "Timestamps are displayed as supplied by source files. Confirm source timezone before drawing time-sensitive conclusions."]
    (out_dir / "timeline.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Timeline events={len(events)} (invalid timestamps={invalid})")

if __name__ == "__main__":
    main()
