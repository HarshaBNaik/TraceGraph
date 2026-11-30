from __future__ import annotations
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the generated TraceGraph dashboard on localhost.")
    parser.add_argument("--case", default="case_alpha", help="Case output folder name.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    directory = ROOT / "outputs" / args.case
    dashboard = directory / "dashboard.html"
    if not dashboard.exists():
        parser.error(f"Dashboard not found: {dashboard}. Run scripts.run_workbench first.")
    handler = partial(SimpleHTTPRequestHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"TraceGraph dashboard: http://127.0.0.1:{args.port}/dashboard.html")
    print("Press Ctrl+C to stop the local server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping TraceGraph dashboard server.")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
