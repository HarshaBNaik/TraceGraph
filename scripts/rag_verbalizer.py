"""Deterministic natural-language verbalization for TraceGraph evidence records."""
from __future__ import annotations

from typing import Any

try:
    from scripts.common import normalize_domain
except ModuleNotFoundError:
    from common import normalize_domain


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _extra_fields_text(record: dict[str, Any], known_keys: set[str]) -> str:
    extras = []
    for key in sorted(record):
        if key in known_keys:
            continue
        val = _clean_str(record.get(key))
        if val:
            extras.append(f"{key}={val}")
    return f" Additional fields: {', '.join(extras)}." if extras else ""


def _verbalize_browser(record: dict[str, Any]) -> str:
    timestamp = _clean_str(record.get("timestamp")) or "unknown timestamp"
    title = _clean_str(record.get("title")) or "untitled page"
    url = _clean_str(record.get("url"))
    domain = normalize_domain(url)
    parts = [f"Browser history visit at {timestamp}: visited page titled '{title}'"]
    if url:
        parts.append(f"at URL {url}")
    if domain:
        parts.append(f"on domain {domain}")
    text = " ".join(parts) + "."
    return text + _extra_fields_text(record, {"timestamp", "title", "url"})


def _verbalize_download(record: dict[str, Any]) -> str:
    timestamp = _clean_str(record.get("timestamp")) or "unknown timestamp"
    filename = _clean_str(record.get("filename")) or "unknown file"
    sha256 = _clean_str(record.get("sha256"))
    source_url = _clean_str(record.get("source_url"))
    size_bytes = _clean_str(record.get("size_bytes"))
    domain = normalize_domain(source_url)

    details = []
    if size_bytes:
        details.append(f"size {size_bytes} bytes")
    if sha256:
        details.append(f"SHA-256 {sha256}")
    detail_str = f" ({', '.join(details)})" if details else ""

    parts = [f"File download event at {timestamp}: downloaded file {filename}{detail_str}"]
    if source_url:
        parts.append(f"from URL {source_url}")
    if domain:
        parts.append(f"on domain {domain}")
    text = " ".join(parts) + "."
    return text + _extra_fields_text(record, {"timestamp", "filename", "sha256", "source_url", "size_bytes"})


def _verbalize_network(record: dict[str, Any]) -> str:
    timestamp = _clean_str(record.get("timestamp")) or "unknown timestamp"
    protocol = _clean_str(record.get("protocol")) or "network"
    src_ip = _clean_str(record.get("src_ip"))
    dst_ip = _clean_str(record.get("dst_ip"))
    dst_port = _clean_str(record.get("dst_port"))
    domain = _clean_str(record.get("domain"))
    norm_domain = normalize_domain(domain)
    bytes_out = _clean_str(record.get("bytes_out"))
    bytes_in = _clean_str(record.get("bytes_in"))

    parts = [f"Network connection log at {timestamp}: {protocol} connection"]
    if src_ip:
        parts.append(f"from source IP {src_ip}")
    if dst_ip:
        parts.append(f"to destination IP {dst_ip}")
    if dst_port:
        parts.append(f"on port {dst_port}")
    if domain:
        domain_desc = domain if norm_domain == domain else f"{domain} ({norm_domain})"
        parts.append(f"involving domain {domain_desc}")

    traffic = []
    if bytes_out:
        traffic.append(f"{bytes_out} bytes out")
    if bytes_in:
        traffic.append(f"{bytes_in} bytes in")
    traffic_str = f" ({', '.join(traffic)})" if traffic else ""

    text = " ".join(parts) + traffic_str + "."
    known = {"timestamp", "src_ip", "dst_ip", "dst_port", "protocol", "domain", "bytes_out", "bytes_in"}
    return text + _extra_fields_text(record, known)


def _verbalize_claim(record: dict[str, Any]) -> str:
    claim_id = _clean_str(record.get("claim_id"))
    speaker = _clean_str(record.get("speaker"))
    claim_text = _clean_str(record.get("claim_text"))
    claim_type = _clean_str(record.get("claim_type"))
    event_type = _clean_str(record.get("event_type"))
    entity = _clean_str(record.get("entity"))
    window_start = _clean_str(record.get("window_start"))
    window_end = _clean_str(record.get("window_end"))

    header = "Recorded claim"
    if claim_id:
        header += f" {claim_id}"
    if speaker:
        header += f" by {speaker}"

    meta = []
    if claim_type:
        meta.append(f"claim type {claim_type}")
    if event_type:
        meta.append(f"event type {event_type}")
    if entity:
        meta.append(f"entity {entity}")
    if window_start or window_end:
        meta.append(f"time window {window_start or 'unspecified'} to {window_end or 'unspecified'}")

    meta_str = f" ({', '.join(meta)})" if meta else ""
    body = f": {claim_text}" if claim_text else "."
    text = f"{header}{meta_str}{body}"
    if not text.endswith("."):
        text += "."
    known = {"claim_id", "speaker", "claim_text", "claim_type", "event_type", "entity", "window_start", "window_end"}
    return text + _extra_fields_text(record, known)


def _verbalize_narrative(item: dict[str, Any], record: dict[str, Any]) -> str:
    source_file = _clean_str(item.get("source_file")) or "conversation.txt"
    row_number = item.get("row_number")
    text_val = _clean_str(record.get("text"))
    loc = f" (line {row_number})" if row_number is not None else ""
    if text_val:
        return f"Narrative statement from {source_file}{loc}: {text_val}"
    return f"Narrative entry from {source_file}{loc}." + _extra_fields_text(record, {"text"})


def _verbalize_generic(item: dict[str, Any], record: dict[str, Any]) -> str:
    source_file = _clean_str(item.get("source_file")) or "unknown_source"
    row_number = item.get("row_number")
    loc = f" row {row_number}" if row_number is not None else ""
    pairs = []
    for key in sorted(record):
        val = _clean_str(record.get(key))
        if val:
            pairs.append(f"{key} is {val}")
    if pairs:
        return f"Evidence record from {source_file}{loc}: {'; '.join(pairs)}."
    return f"Evidence record from {source_file}{loc} with no populated fields."


def verbalize_record(item: dict[str, Any]) -> str:
    """Convert an indexed evidence item into a deterministic natural-language description.

    Preserves exact original values and never mutates the input item or its record.
    """
    if not isinstance(item, dict):
        return ""
    source_file = _clean_str(item.get("source_file")).lower()
    raw_record = item.get("record")
    record: dict[str, Any] = raw_record if isinstance(raw_record, dict) else {}

    if source_file == "browser_history.csv":
        return _verbalize_browser(record)
    if source_file == "downloads.csv":
        return _verbalize_download(record)
    if source_file == "network_logs.csv":
        return _verbalize_network(record)
    if source_file == "claims.csv":
        return _verbalize_claim(record)
    if source_file == "conversation.txt":
        return _verbalize_narrative(item, record)
    return _verbalize_generic(item, record)


def verbalize_evidence_index(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return enriched copies of evidence items with a ``verbalized_text`` field."""
    enriched: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        copy_item = dict(item)
        copy_item["verbalized_text"] = verbalize_record(item)
        enriched.append(copy_item)
    return enriched
