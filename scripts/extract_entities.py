from __future__ import annotations
import argparse, json, re
from pathlib import Path
try:
    from scripts.common import write_json
except ModuleNotFoundError:
    from common import write_json

PATTERNS = {
    "emails": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "urls": re.compile(r"https?://[^\s,;\"'<>]+", re.IGNORECASE),
    "ip_addresses": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "hashes": re.compile(r"\b(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{40}|[a-fA-F0-9]{64})\b"),
    "filenames": re.compile(r"\b[A-Za-z0-9_.-]+\.(?:exe|dll|pdf|docx|zip|rar|js|ps1|bat|txt)\b", re.IGNORECASE),
    "times": re.compile(r"\b\d{1,2}:\d{2}\s?(?:AM|PM|am|pm)?\b"),
}


def extract(text: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for category, pattern in PATTERNS.items():
        values = pattern.findall(text)
        if category == "urls":
            values = [v.rstrip(".,;:!?)") for v in values]
        if category == "ip_addresses":
            values = [v for v in values if all(0 <= int(part) <= 255 for part in v.split("."))]
        result[category] = sorted(set(values), key=str.lower)
    domains = set()
    for url in result["urls"]:
        host = url.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0].lower().rstrip(".")
        if host:
            domains.add(host)
    for email in result["emails"]:
        domains.add(email.rsplit("@", 1)[1].lower())
    result["domains"] = sorted(domains)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract entities from all supported case evidence files.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    case_dir, out_dir = Path(args.case), Path(args.out)
    content = []
    for path in sorted(case_dir.glob("*")):
        if path.is_file() and path.suffix.lower() in {".txt", ".csv", ".log", ".json"}:
            content.append(path.read_text(encoding="utf-8", errors="replace"))
    entities = extract("\n".join(content))
    write_json(out_dir / "entities.json", entities)
    print(json.dumps(entities, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
