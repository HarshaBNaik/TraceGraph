from __future__ import annotations
import argparse, csv
from pathlib import Path

CONVERSATION = """Alice: I received an urgent account verification email from support@banksecure.com.
Bob: The headers show a sender IP of 192.168.10.45 and the landing URL http://banksecure-verification.com/login.
Alice: I clicked the link at 10:15 AM but did not enter credentials. I later found AccountDetails.exe in Downloads.
Bob: We will hash the file, preserve browser history, correlate DNS and HTTP logs, reset passwords, and document the chain of custody.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the synthetic TraceGraph Case Alpha training dataset.")
    parser.add_argument("--out", default="data/case_alpha")
    args = parser.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    (out / "conversation.txt").write_text(CONVERSATION, encoding="utf-8")
    files = {
        "browser_history.csv": (["timestamp", "title", "url"], [
            ["2026-07-01 10:14:59", "BankSecure Verification", "http://banksecure-verification.com/login"],
            ["2026-07-01 10:17:22", "Account Details", "http://banksecure-verification.com/account-details"],
            ["2026-07-01 10:30:00", "Password Reset", "https://accounts.example.com/reset"],
        ]),
        "downloads.csv": (["timestamp", "filename", "sha256", "source_url", "size_bytes"], [
            ["2026-07-01 10:20:00", "AccountDetails.exe", "b6f4d1a2f00d2b5f71d1d5d61badcafe00112233445566778899aabbccddeeff",
             "http://banksecure-verification.com/download/AccountDetails.exe", "384512"],
        ]),
        "network_logs.csv": (["timestamp", "src_ip", "dst_ip", "dst_port", "protocol", "domain", "bytes_out", "bytes_in"], [
            ["2026-07-01 10:20:22", "10.10.4.23", "192.168.10.45", "443", "TLS", "banksecure-verification.com", "982", "5481"],
        ]),
        "claims.csv": (["claim_id", "speaker", "claim_text", "claim_type", "event_type", "entity", "window_start", "window_end"], [
            ["CLM-001", "Simulated investigator test claim",
             "No file was downloaded from banksecure-verification.com during the monitored period.",
             "negative_event", "download", "banksecure-verification.com", "2026-07-01 10:00:00", "2026-07-01 10:25:00"],
        ]),
    }
    for filename, (headers, rows) in files.items():
        with (out / filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle); writer.writerow(headers); writer.writerows(rows)
    print(f"Synthetic TraceGraph case created at {out}")

if __name__ == "__main__":
    main()
