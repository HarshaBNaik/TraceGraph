from __future__ import annotations

import base64
import csv
import email.policy
import json
import socket
import sqlite3
import struct
import xml.etree.ElementTree as ET
import zlib
from email.parser import BytesParser
from pathlib import Path
from typing import Any, Callable

from backend.app.ingestion.types import EvidenceParsingError, NormalizedRecord, ParseResult

MAX_RECORDS_PER_FILE = 5000
MAX_PARSER_ERRORS = 100


def _append_error(result: ParseResult, message: str) -> None:
    if len(result.errors) < MAX_PARSER_ERRORS:
        result.errors.append(message)
    elif len(result.errors) == MAX_PARSER_ERRORS:
        result.errors.append(f"Further parsing errors omitted after {MAX_PARSER_ERRORS} records.")


def _append_record(result: ParseResult, record: NormalizedRecord) -> None:
    if len(result.records) >= MAX_RECORDS_PER_FILE:
        raise EvidenceParsingError(
            f"Record limit of {MAX_RECORDS_PER_FILE} exceeded; file was not ingested."
        )
    result.records.append(record)


def _require_records(result: ParseResult, file_format: str) -> ParseResult:
    if not result.records:
        detail = "; ".join(result.errors) or "No records were found."
        raise EvidenceParsingError(f"Unable to extract records from {file_format}: {detail}")
    return result


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {"value": value}


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Non-standard JSON constant {value!r} is not allowed.")


def parse_csv(path: Path) -> ParseResult:
    result = ParseResult()
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            sample = handle.read(8192)
            handle.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.reader(handle, dialect, strict=True)
            headers = next(reader, None)
            if not headers or any(not name.strip() for name in headers):
                raise EvidenceParsingError("CSV must contain a non-empty header row.")
            if len(set(headers)) != len(headers):
                raise EvidenceParsingError("CSV contains duplicate column names.")
            for line_number, row in enumerate(reader, start=2):
                if not row or all(not value.strip() for value in row):
                    continue
                if len(row) != len(headers):
                    _append_error(
                        result,
                        f"Line {line_number}: expected {len(headers)} fields, found {len(row)}.",
                    )
                    continue
                _append_record(
                    result,
                    NormalizedRecord(
                        source_reference=f"line:{line_number}",
                        record_type="csv_row",
                        data=dict(zip(headers, row)),
                    ),
                )
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        if not result.records:
            raise EvidenceParsingError(f"Invalid CSV: {exc}") from exc
        _append_error(result, f"CSV read error: {exc}")
    return _require_records(result, "CSV")


def parse_text(path: Path) -> ParseResult:
    result = ParseResult()
    headers: list[str] | None = None
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, start=1):
                text = line.rstrip("\r\n")
                if not text.strip():
                    continue
                if text.startswith("#fields\t"):
                    headers = text.split("\t")[1:]
                    if not headers or any(not name for name in headers) or len(set(headers)) != len(headers):
                        raise EvidenceParsingError(f"Line {line_number}: invalid Zeek #fields header.")
                    _append_record(
                        result,
                        NormalizedRecord(
                            source_reference=f"line:{line_number}",
                            record_type="zeek_metadata",
                            data={"text": text},
                        ),
                    )
                elif headers is not None and text.startswith("#"):
                    _append_record(
                        result,
                        NormalizedRecord(
                            source_reference=f"line:{line_number}",
                            record_type="zeek_metadata",
                            data={"text": text},
                        ),
                    )
                elif headers is not None:
                    values = text.split("\t")
                    if len(values) != len(headers):
                        _append_error(
                            result,
                            f"Line {line_number}: expected {len(headers)} tab-separated fields, found {len(values)}.",
                        )
                        continue
                    _append_record(
                        result,
                        NormalizedRecord(
                            source_reference=f"line:{line_number}",
                            record_type="dns_log_record" if "query" in headers else "zeek_log_record",
                            data=dict(zip(headers, values)),
                        ),
                    )
                else:
                    _append_record(
                        result,
                        NormalizedRecord(
                            source_reference=f"line:{line_number}",
                            record_type="text_line",
                            data={"text": text},
                        ),
                    )
    except (UnicodeDecodeError, OSError) as exc:
        raise EvidenceParsingError(f"Invalid UTF-8 text file: {exc}") from exc
    return _require_records(result, "text file")


def parse_json(path: Path) -> ParseResult:
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            value = json.load(handle, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, OSError, RecursionError, ValueError) as exc:
        raise EvidenceParsingError(f"Invalid JSON: {exc}") from exc

    values = value if isinstance(value, list) else [value]
    if not values:
        raise EvidenceParsingError("JSON array contains no records.")
    if len(values) > MAX_RECORDS_PER_FILE:
        raise EvidenceParsingError(
            f"Record limit of {MAX_RECORDS_PER_FILE} exceeded; file was not ingested."
        )
    return ParseResult(
        records=[
            NormalizedRecord(
                source_reference=f"record:{index}",
                record_type="json_record",
                data=_mapping(item),
            )
            for index, item in enumerate(values, start=1)
        ]
    )


def parse_jsonl(path: Path) -> ParseResult:
    result = ParseResult()
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line, parse_constant=_reject_json_constant)
                except (json.JSONDecodeError, RecursionError, ValueError) as exc:
                    _append_error(result, f"Line {line_number}: invalid JSON: {exc}.")
                    continue
                _append_record(
                    result,
                    NormalizedRecord(
                        source_reference=f"line:{line_number}",
                        record_type="jsonl_record",
                        data=_mapping(value),
                    ),
                )
    except (UnicodeDecodeError, OSError) as exc:
        if not result.records:
            raise EvidenceParsingError(f"Invalid JSONL: {exc}") from exc
        _append_error(result, f"JSONL read error: {exc}")
    return _require_records(result, "JSONL")


def _message_body(message) -> tuple[str, list[str]]:
    text_parts: list[str] = []
    errors: list[str] = []
    for part in message.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        if part.get_content_type() not in {"text/plain", "text/html"}:
            continue
        try:
            body = part.get_content()
        except (LookupError, UnicodeDecodeError, KeyError) as exc:
            errors.append(f"Could not decode {part.get_content_type()} body: {exc}")
            continue
        if isinstance(body, str) and body.strip():
            text_parts.append(body)
    return "\n".join(text_parts), errors


def parse_eml(path: Path) -> ParseResult:
    try:
        message = BytesParser(policy=email.policy.default).parsebytes(path.read_bytes())
    except OSError as exc:
        raise EvidenceParsingError(f"Could not read EML message: {exc}") from exc

    body, errors = _message_body(message)
    headers = {
        key.lower(): str(message.get(key))
        for key in ("From", "To", "Cc", "Subject", "Date", "Message-ID")
        if message.get(key) is not None
    }
    attachments = [
        {
            "filename": part.get_filename(),
            "content_type": part.get_content_type(),
            "size_bytes": len(part.get_payload(decode=True) or b""),
        }
        for part in message.walk()
        if part.get_content_disposition() == "attachment"
    ]
    if not headers:
        raise EvidenceParsingError("EML must contain at least one recognized message header.")

    result = ParseResult(
        records=[
            NormalizedRecord(
                source_reference="message:1",
                record_type="email_message",
                data={"headers": headers, "body_text": body, "attachments": attachments},
            )
        ],
        errors=errors,
    )
    if message.defects:
        _append_error(
            result,
            "Email parser reported defects: " + ", ".join(type(defect).__name__ for defect in message.defects),
        )
    return result


def parse_pdf(path: Path) -> ParseResult:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, PdfReadError

    try:
        with path.open("rb") as handle:
            if not handle.read(8).startswith(b"%PDF-"):
                raise EvidenceParsingError("PDF signature is missing.")
            reader = PdfReader(handle, strict=True)
            if reader.is_encrypted and not reader.decrypt(""):
                raise EvidenceParsingError("Encrypted PDFs require a password and are not processed.")
            if not reader.pages:
                raise EvidenceParsingError("PDF contains no pages.")
            result = ParseResult()
            for page_number, page in enumerate(reader.pages, start=1):
                try:
                    text = page.extract_text() or ""
                except (PdfReadError, FileNotDecryptedError, ValueError) as exc:
                    _append_error(result, f"Page {page_number}: text extraction failed: {exc}")
                    continue
                _append_record(
                    result,
                    NormalizedRecord(
                        source_reference=f"page:{page_number}",
                        record_type="pdf_page",
                        data={"page_number": page_number, "text": text},
                    ),
                )
    except EvidenceParsingError:
        raise
    except (OSError, PdfReadError, FileNotDecryptedError, ValueError, zlib.error) as exc:
        raise EvidenceParsingError(f"Invalid or unreadable PDF file: {exc}") from exc
    return _require_records(result, "PDF")


def _sqlite_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"encoding": "base64", "value": base64.b64encode(value).decode("ascii")}
    return value


def parse_sqlite(path: Path) -> ParseResult:
    result = ParseResult()
    connection = None
    try:
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        connection.execute("PRAGMA query_only=ON")
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        if not tables:
            raise EvidenceParsingError("SQLite database contains no user tables.")
        for table_name in tables:
            quoted_table = '"' + table_name.replace('"', '""') + '"'
            cursor = connection.execute(f"SELECT * FROM {quoted_table} LIMIT ?", (MAX_RECORDS_PER_FILE + 1,))
            columns = [column[0] for column in cursor.description or []]
            for row_number, row in enumerate(cursor, start=1):
                if len(result.records) >= MAX_RECORDS_PER_FILE:
                    raise EvidenceParsingError(
                        f"Record limit of {MAX_RECORDS_PER_FILE} exceeded; file was not ingested."
                    )
                result.records.append(
                    NormalizedRecord(
                        source_reference=f"table:{table_name}:row:{row_number}",
                        record_type="sqlite_row",
                        data={column: _sqlite_value(value) for column, value in zip(columns, row)},
                    )
                )
    except sqlite3.Error as exc:
        if not result.records:
            raise EvidenceParsingError(f"Invalid or unreadable SQLite database: {exc}") from exc
        _append_error(result, f"SQLite read error: {exc}")
    finally:
        if connection is not None:
            connection.close()
    return _require_records(result, "SQLite database")


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_evtx(path: Path) -> ParseResult:
    try:
        from Evtx.Evtx import Evtx
        from Evtx.BinaryParser import ParseException
    except ImportError as exc:
        raise EvidenceParsingError("EVTX support requires the python-evtx package.") from exc

    try:
        with path.open("rb") as handle:
            if handle.read(8) != b"ElfFile\x00":
                raise EvidenceParsingError("EVTX file header is invalid.")
    except OSError as exc:
        raise EvidenceParsingError(f"Could not read EVTX file: {exc}") from exc

    result = ParseResult()
    try:
        with Evtx(str(path)) as log:
            for index, event_record in enumerate(log.records(), start=1):
                xml = event_record.xml()
                root = ET.fromstring(xml)
                system: dict[str, Any] = {}
                event_data: dict[str, Any] = {}
                for element in root.iter():
                    name = _local_name(element.tag)
                    if name == "System":
                        for item in element:
                            system[_local_name(item.tag)] = item.attrib or item.text
                    elif name == "Data":
                        field_name = element.attrib.get("Name", f"Data{len(event_data) + 1}")
                        event_data[field_name] = element.text
                _append_record(
                    result,
                    NormalizedRecord(
                        source_reference=f"event:{index}",
                        record_type="windows_event",
                        data={"system": system, "event_data": event_data, "xml": xml},
                    ),
                )
    except EvidenceParsingError:
        raise
    except (OSError, ValueError, ET.ParseError, ParseException, struct.error) as exc:
        if not result.records:
            raise EvidenceParsingError(f"Invalid or unreadable EVTX file: {exc}") from exc
        _append_error(result, f"EVTX read error: {exc}")
    return _require_records(result, "EVTX file")


def _ip_text(raw: bytes, version: int) -> str:
    return socket.inet_ntop(socket.AF_INET6 if version == 6 else socket.AF_INET, raw)


def _dns_details(udp_payload: bytes) -> dict[str, Any]:
    import dpkt

    message = dpkt.dns.DNS(udp_payload)
    return {
        "dns_id": message.id,
        "dns_query": [question.name for question in message.qd],
        "dns_answers": [
            {
                "name": answer.name,
                "type": answer.type,
                "ttl": answer.ttl,
                "rdata_base64": base64.b64encode(answer.rdata).decode("ascii"),
            }
            for answer in message.an
        ],
    }


def _packet_record(packet: bytes, timestamp: float, index: int, dpkt_module, link_type: int) -> NormalizedRecord:
    if link_type == dpkt_module.pcap.DLT_EN10MB:
        network = dpkt_module.ethernet.Ethernet(packet).data
    elif link_type in {
        dpkt_module.pcap.DLT_RAW,
        dpkt_module.pcap.DLT_IPV4,
        dpkt_module.pcap.DLT_IPV6,
        101,
    }:
        version = packet[0] >> 4
        if version == 4:
            network = dpkt_module.ip.IP(packet)
        elif version == 6:
            network = dpkt_module.ip6.IP6(packet)
        else:
            raise EvidenceParsingError(f"Packet {index}: unsupported raw IP version.")
    else:
        raise EvidenceParsingError(f"PCAP link type {link_type} is not supported.")

    if isinstance(network, dpkt_module.ip.IP):
        version = 4
        transport = network.data
        protocol = dpkt_module.ip.IP.get_proto(network.p)
        src_ip = _ip_text(network.src, version)
        dst_ip = _ip_text(network.dst, version)
    elif isinstance(network, dpkt_module.ip6.IP6):
        version = 6
        transport = network.data
        protocol = "IPv6"
        src_ip = _ip_text(network.src, version)
        dst_ip = _ip_text(network.dst, version)
    else:
        protocol = type(network).__name__
        transport = None
        src_ip = ""
        dst_ip = ""

    data: dict[str, Any] = {
        "timestamp": timestamp,
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "protocol": protocol,
        "packet_size": len(packet),
    }
    if isinstance(transport, (dpkt_module.tcp.TCP, dpkt_module.udp.UDP)):
        data["src_port"] = transport.sport
        data["dst_port"] = transport.dport
        if isinstance(transport, dpkt_module.udp.UDP) and (transport.sport == 53 or transport.dport == 53):
            try:
                data.update(_dns_details(transport.data))
            except (dpkt_module.UnpackError, ValueError) as exc:
                raise EvidenceParsingError(f"Packet {index}: malformed DNS payload: {exc}") from exc

    return NormalizedRecord(
        source_reference=f"packet:{index}",
        record_type="network_packet",
        data=data,
    )


def parse_pcap(path: Path, file_format: str) -> ParseResult:
    try:
        import dpkt
    except ImportError as exc:
        raise EvidenceParsingError("PCAP support requires the dpkt package.") from exc

    result = ParseResult()
    try:
        with path.open("rb") as handle:
            reader = dpkt.pcapng.Reader(handle) if file_format == "pcapng" else dpkt.pcap.Reader(handle)
            link_type = reader.datalink()
            for index, (timestamp, packet) in enumerate(reader, start=1):
                try:
                    record = _packet_record(packet, timestamp, index, dpkt, link_type)
                except (dpkt.UnpackError, ValueError, IndexError, struct.error) as exc:
                    _append_error(result, f"Packet {index}: malformed packet: {exc}")
                    continue
                _append_record(result, record)
    except EvidenceParsingError:
        raise
    except (OSError, ValueError, dpkt.NeedData, dpkt.UnpackError, struct.error) as exc:
        if not result.records:
            raise EvidenceParsingError(f"Invalid or unreadable PCAP file: {exc}") from exc
        _append_error(result, f"PCAP read error: {exc}")
    return _require_records(result, "PCAP capture")


PARSER_BY_FORMAT: dict[str, Callable[[Path], ParseResult]] = {
    "csv": parse_csv,
    "txt": parse_text,
    "json": parse_json,
    "jsonl": parse_jsonl,
    "pdf": parse_pdf,
    "eml": parse_eml,
    "sqlite": parse_sqlite,
    "evtx": parse_evtx,
}


def parse_evidence_file(path: Path, file_format: str) -> ParseResult:
    if file_format in {"pcap", "pcapng"}:
        return parse_pcap(path, file_format)
    parser = PARSER_BY_FORMAT.get(file_format)
    if parser is None:
        raise EvidenceParsingError(f"No parser is available for {file_format!r}.")
    return parser(path)
