from __future__ import annotations
import argparse, uuid
from datetime import datetime, timezone
from pathlib import Path
try:
    from scripts.common import load_json, write_json
except ModuleNotFoundError:
    from common import load_json, write_json


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def indicator(pattern: str, name: str) -> dict:
    now = utc_now()
    return {"type": "indicator", "spec_version": "2.1", "id": f"indicator--{uuid.uuid4()}",
            "created": now, "modified": now, "name": name, "pattern_type": "stix",
            "pattern": pattern, "valid_from": now}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export extracted IOCs as a simplified STIX 2.1 indicator bundle.")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out = Path(args.out); entities = load_json(out / "entities.json", {})
    objects = []
    for ip in entities.get("ip_addresses", []):
        objects.append(indicator(f"[ipv4-addr:value = '{ip}']", f"IP {ip}"))
    for url in entities.get("urls", []):
        escaped = url.replace("'", "\\'")
        objects.append(indicator(f"[url:value = '{escaped}']", f"URL {url}"))
    for digest in entities.get("hashes", []):
        algorithm = {32: "MD5", 40: "SHA-1", 64: "SHA-256"}.get(len(digest))
        if algorithm:
            objects.append(indicator(f"[file:hashes.'{algorithm}' = '{digest.lower()}']", f"{algorithm} {digest[:12]}"))
    write_json(out / "stix_bundle.json", {"type": "bundle", "id": f"bundle--{uuid.uuid4()}", "objects": objects})
    print(f"Wrote {len(objects)} simplified STIX 2.1 indicators.")

if __name__ == "__main__":
    main()
