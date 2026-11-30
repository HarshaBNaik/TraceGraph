from __future__ import annotations
import argparse
from pathlib import Path
try:
    from scripts.common import build_evidence_index, write_json
except ModuleNotFoundError:
    from common import build_evidence_index, write_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Index source evidence with stable provenance IDs.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    records = build_evidence_index(Path(args.case))
    write_json(Path(args.out) / "evidence_index.json", records)
    print(f"Indexed {len(records)} evidence records.")

if __name__ == "__main__":
    main()
