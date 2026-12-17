from __future__ import annotations

from functools import partial
from http.server import ThreadingHTTPServer
from io import BytesIO
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from scripts.serve_dashboard import DashboardRequestHandler, resolve_case_directory


def test_report_case_directory_is_limited_to_direct_output_child(tmp_path):
    assert resolve_case_directory("case_alpha", tmp_path) == tmp_path / "case_alpha"


def test_report_case_directory_rejects_parent_and_nested_paths(tmp_path):
    for case_name in ("../outside", "nested/case", str(tmp_path.parent / "outside")):
        with pytest.raises(ValueError, match="direct child"):
            resolve_case_directory(case_name, tmp_path)


def test_report_cors_is_restricted_to_the_frontend_origin():
    class RecordingHandler(DashboardRequestHandler):
        def send_header(self, name, value):
            self.headers_sent.append((name, value))

        def flush_headers(self):
            pass

    handler = RecordingHandler.__new__(RecordingHandler)
    handler.headers_sent = []
    handler.headers = {"Origin": "http://127.0.0.1:5173"}
    handler.request_version = "HTTP/1.1"
    handler._headers_buffer = []
    handler.wfile = BytesIO()
    handler.end_headers()
    assert ("Access-Control-Allow-Origin", "http://127.0.0.1:5173") in handler.headers_sent

    handler.headers_sent = []
    handler.headers = {"Origin": "http://localhost:5173"}
    handler._headers_buffer = []
    handler.wfile = BytesIO()
    handler.end_headers()
    assert not any(name == "Access-Control-Allow-Origin" for name, _ in handler.headers_sent)


def test_missing_report_directory_returns_not_found(tmp_path):
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        partial(DashboardRequestHandler, directory=str(tmp_path / "missing-report")),
    )
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        request = Request(
            f"http://127.0.0.1:{server.server_port}/dashboard.html",
            method="HEAD",
        )
        with pytest.raises(HTTPError) as error:
            urlopen(request)
        assert error.value.code == 404
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
