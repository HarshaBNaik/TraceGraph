from __future__ import annotations
import argparse
from datetime import timezone
from pathlib import Path
try:
    from scripts.common import build_evidence_index, normalize_domain, parse_timestamp, write_json
except ModuleNotFoundError:
    from common import build_evidence_index, normalize_domain, parse_timestamp, write_json

EVENT_FILES = {
    "download": "downloads.csv",
    "browser_visit": "browser_history.csv",
    "network_connection": "network_logs.csv",
}


def comparable_time(value):
    parsed = parse_timestamp(value)
    if parsed and parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def record_matches_entity(record: dict, entity: str) -> bool:
    target = entity.strip().lower()
    if not target:
        return True
    domain = normalize_domain(target)
    if domain:
        for key in ("url", "source_url", "domain"):
            if normalize_domain(record.get(key, "")) == domain:
                return True
    combined = " ".join(str(v) for v in record.values()).lower()
    return target in combined


def detect(case_dir: Path) -> list[dict]:
    indexed = build_evidence_index(case_dir)
    claims = [item for item in indexed if item["source_file"] == "claims.csv"]
    results = []
    for claim_item in claims:
        claim = claim_item["record"]
        claim_type = (claim.get("claim_type") or "").strip().lower()
        event_type = (claim.get("event_type") or "").strip().lower()
        event_file = EVENT_FILES.get(event_type)
        if claim_type not in {"negative_event", "positive_event"} or not event_file:
            results.append({
                "contradiction_id": f"CON-{len(results)+1:03d}",
                "claim_evidence_id": claim_item["evidence_id"],
                "claim_text": claim.get("claim_text", ""),
                "status": "NOT_EVALUATED",
                "reason": "Claim type or event type is not supported by the deterministic contradiction rules.",
                "matching_evidence": [],
            })
            continue
        start = comparable_time(claim.get("window_start"))
        end = comparable_time(claim.get("window_end"))
        matches = []
        for item in indexed:
            if item["source_file"] != event_file:
                continue
            record = item["record"]
            event_time = comparable_time(record.get("timestamp"))
            if start and event_time and event_time < start:
                continue
            if end and event_time and event_time > end:
                continue
            # When a window is supplied, an event with an invalid timestamp cannot be placed inside it.
            if (start or end) and event_time is None:
                continue
            if record_matches_entity(record, claim.get("entity", "")):
                matches.append({
                    "evidence_id": item["evidence_id"],
                    "source_file": item["source_file"],
                    "row_number": item["row_number"],
                    "record": record,
                })
        if claim_type == "negative_event" and matches:
            status = "CONTRADICTION"
            reason = "The statement denies an event, but one or more matching event records exist within the declared scope."
        elif claim_type == "negative_event":
            status = "NO_CONFLICT_FOUND"
            reason = "No matching event record was found in the selected evidence and time window. This does not prove the event did not occur."
        elif matches:
            status = "SUPPORTED_BY_RECORDS"
            reason = "At least one matching event record was found. This is corroboration, not proof that the claim is fully accurate."
        else:
            status = "NOT_CORROBORATED"
            reason = "No matching event record was found. Missing records are not, by themselves, proof of a contradiction."
        results.append({
            "contradiction_id": f"CON-{len(results)+1:03d}",
            "claim_evidence_id": claim_item["evidence_id"],
            "claim_source": claim.get("speaker") or claim.get("source") or "Investigator-entered claim",
            "claim_text": claim.get("claim_text", ""),
            "claim_type": claim_type,
            "event_type": event_type,
            "entity": claim.get("entity", ""),
            "status": status,
            "reason": reason,
            "matching_evidence": matches,
            "review_note": "Rule-based triage only. Verify completeness, clock settings, source reliability and context before making an investigative conclusion.",
        })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Check investigator-entered claims against observed evidence records.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    results = detect(Path(args.case))
    write_json(Path(args.out) / "contradictions.json", results)
    conflicts = sum(item.get("status") == "CONTRADICTION" for item in results)
    print(f"Claims evaluated={len(results)}; potential contradictions={conflicts}")

if __name__ == "__main__":
    main()
