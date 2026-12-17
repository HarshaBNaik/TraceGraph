from __future__ import annotations
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS_ROOT = (ROOT / "outputs").resolve()
FRONTEND_ORIGIN = "http://127.0.0.1:5173"


class DashboardRequestHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Vary", "Origin")
        if self.headers.get("Origin") == FRONTEND_ORIGIN:
            self.send_header("Access-Control-Allow-Origin", FRONTEND_ORIGIN)
        super().end_headers()

    def translate_path(self, path: str) -> str:
        resolved_root = Path(self.directory).resolve()
        resolved_path = Path(super().translate_path(path)).resolve()
        if resolved_path != resolved_root and resolved_root not in resolved_path.parents:
            return str(resolved_root / "__tracegraph_report_path_not_found__")
        return str(resolved_path)


def resolve_case_directory(case_name: str, outputs_root: Path = OUTPUTS_ROOT) -> Path:
    root = outputs_root.resolve()
    directory = (root / case_name).resolve()
    if directory.parent != root:
        raise ValueError("The report case must be a direct child of the outputs directory.")
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the generated TraceGraph dashboard on localhost.")
    parser.add_argument("--case", default="case_alpha", help="Case output folder name.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        directory = resolve_case_directory(args.case)
    except ValueError as exc:
        parser.error(str(exc))
    dashboard = directory / "dashboard.html"
    if not dashboard.is_file():
        print("No dashboard.html is present in the selected output directory; requests will return 404.")
    handler = partial(DashboardRequestHandler, directory=str(directory))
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
