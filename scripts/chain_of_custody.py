"""Create and verify a SHA-256 integrity manifest for case source files."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
try:
    from scripts.common import sha256_file
except ModuleNotFoundError:
    from common import sha256_file


def create_manifest(case_dir: Path, out_dir: Path) -> list[dict[str, str]]:
    rows = []
    for path in sorted(p for p in case_dir.rglob("*") if p.is_file()):
        rows.append({
            "relative_path": path.relative_to(case_dir).as_posix(),
            "size_bytes": str(path.stat().st_size),
            "sha256": sha256_file(path),
            "captured_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "evidence_manifest.csv"
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["relative_path", "size_bytes", "sha256", "captured_at_utc"])
        writer.writeheader()
        writer.writerows(rows)
    return rows


def verify_manifest(case_dir: Path, out_dir: Path) -> list[dict[str, str]]:
    manifest = out_dir / "evidence_manifest.csv"
    if not manifest.exists():
        raise FileNotFoundError(f"No evidence manifest found at {manifest}. Run pipeline first.")
    results = []
    with manifest.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            path = case_dir / row["relative_path"]
            if not path.exists():
                status, current_hash = "MISSING", ""
            else:
                current_hash = sha256_file(path)
                status = "UNCHANGED" if current_hash == row["sha256"] else "MODIFIED"
            results.append({"relative_path": row["relative_path"], "status": status,
                            "original_sha256": row["sha256"], "current_sha256": current_hash})
    # Detect files added after the baseline as well.
    known = {r["relative_path"] for r in results}
    for path in sorted(p for p in case_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(case_dir).as_posix()
        if rel not in known:
            results.append({"relative_path": rel, "status": "NEW_FILE", "original_sha256": "",
                            "current_sha256": sha256_file(path)})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or verify a SHA-256 evidence integrity manifest.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--mode", choices=["create", "verify"], default="create")
    args = parser.parse_args()
    case_dir, out_dir = Path(args.case), Path(args.out)
    if args.mode == "create":
        rows = create_manifest(case_dir, out_dir)
        print(f"Created integrity baseline for {len(rows)} source files.")
    else:
        rows = verify_manifest(case_dir, out_dir)
        for row in rows:
            print(f"{row['status']:9} {row['relative_path']}")
        unchanged = sum(r["status"] == "UNCHANGED" for r in rows)
        print(f"Verification: {unchanged}/{len(rows)} files unchanged.")
        if any(r["status"] != "UNCHANGED" for r in rows):
            raise SystemExit(2)

if __name__ == "__main__":
    main()
