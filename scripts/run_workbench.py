from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_module(module: str, *arguments: str) -> None:
    command = [sys.executable, "-m", module, *arguments]
    print("\n>>>", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the complete TraceGraph investigation pipeline.")
    parser.add_argument("--case", required=True, help="Path to a case folder containing supported CSV/TXT evidence.")
    parser.add_argument("--window-minutes", type=int, default=10, help="Maximum time gap for cross-source correlation (default: 10).")
    args = parser.parse_args()
    case_dir = Path(args.case)
    if not case_dir.is_absolute():
        case_dir = (ROOT / case_dir).resolve()
    if not case_dir.is_dir():
        parser.error(f"Case folder does not exist: {case_dir}")
    out_dir = ROOT / "outputs" / case_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    case_arg, out_arg = str(case_dir), str(out_dir)

    # Create the integrity baseline once. On later runs, stop if source files changed.
    manifest = out_dir / "evidence_manifest.csv"
    if manifest.exists():
        run_module("scripts.chain_of_custody", "--case", case_arg, "--out", out_arg, "--mode", "verify")
    else:
        run_module("scripts.chain_of_custody", "--case", case_arg, "--out", out_arg, "--mode", "create")

    run_module("scripts.evidence_index", "--case", case_arg, "--out", out_arg)
    run_module("scripts.extract_entities", "--case", case_arg, "--out", out_arg)
    run_module("scripts.timeline_fusion", "--case", case_arg, "--out", out_arg)
    run_module("scripts.correlate_evidence", "--case", case_arg, "--out", out_arg,
                "--window-minutes", str(args.window_minutes))
    run_module("scripts.detect_contradictions", "--case", case_arg, "--out", out_arg)
    run_module("scripts.build_graph", "--case", case_arg, "--out", out_arg)
    run_module("scripts.build_stix_bundle", "--out", out_arg)
    run_module("scripts.browser_profile_ai", "--case", case_arg, "--out", out_arg)
    run_module("scripts.forensic_rag", "--case", case_arg, "--out", out_arg,
                "--question", "Which records support a suspicious browsing and download sequence?")
    run_module("scripts.explainable_findings", "--out", out_arg)
    run_module("scripts.generate_report", "--case", case_arg, "--out", out_arg)
    run_module("scripts.build_dashboard", "--out", out_arg)
    print(f"\nTraceGraph completed. Results: {out_dir}")
    print(f"Open dashboard directly: {out_dir / 'dashboard.html'}")

if __name__ == "__main__":
    main()
