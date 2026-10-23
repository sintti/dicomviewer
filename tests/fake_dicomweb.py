"""A small DICOMweb server on localhost, for the PACS tests.

Answers QIDO-RS study searches from a list of DICOM JSON studies, checks HTTP
Basic credentials when it has them, and can be told to fail in the ways a
real server does: refuse the login, answer with an error, answer something
that is not DICOM JSON, answer too slowly, or send the client elsewhere.
"""

from __future__ import annotations

import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


class FakeDicomWeb:
    """``with FakeDicomWeb() as server: server.url`` is its DICOMweb root."""

    def __init__(self, user: str = "", password: str = ""):
        self.user, self.password = user, password
        self.studies: list[dict] = []
        #: None to answer normally, or an HTTP status to answer with instead.
        self.fail_with: int | None = None
        #: Answer with this body, as text/html, instead of DICOM JSON.
        self.html: str | None = None
        self.delay_s = 0.0
        #: Paths answered with 302 Found, sending the client to the URL given.
        self.redirects: dict[str, str] = {}
        self.requests: list[tuple[str, dict, dict]] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                parts = urlsplit(self.path)
                fake.requests.append((parts.path, parse_qs(parts.query), dict(self.headers)))
                if fake.delay_s:
                    time.sleep(fake.delay_s)
                if parts.path in fake.redirects:
                    self.send_response(302)
                    self.send_header("Location", fake.redirects[parts.path])
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                if fake.user:
                    expected = "Basic " + base64.b64encode(
                        f"{fake.user}:{fake.password}".encode()).decode()
                    if self.headers.get("Authorization") != expected:
                        return self._answer(401, b"", "text/plain")
                if fake.fail_with:
                    return self._answer(fake.fail_with, b"", "text/plain")
                if fake.html is not None:
                    return self._answer(200, fake.html.encode(), "text/html")
                if parts.path != "/dicom-web/studies":
                    return self._answer(404, b"", "text/plain")
                if not fake.studies:
                    return self._answer(204, b"", "application/dicom+json")
                limit = int(parse_qs(parts.query).get("limit", ["100"])[0])
                body = json.dumps(fake.studies[:limit]).encode()
                self._answer(200, body, "application/dicom+json")

            def _answer(self, status, body, kind):
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass                # the client gave up waiting

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}/dicom-web"

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()
