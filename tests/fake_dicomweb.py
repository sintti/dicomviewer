"""A small DICOMweb server on localhost, for the PACS tests.

Answers QIDO-RS study searches from a list of DICOM JSON studies, matching
patient name and ID, accession number, modality and date, a page at a time
with ``offset`` and ``limit``; lists a study's series and sends a series'
images by WADO-RS, as multipart DICOM. Checks HTTP Basic credentials when it has
them, and can be told to fail in the ways a real server does: refuse the
login, answer with an error, answer something that is not DICOM JSON, answer
too slowly, or send the client elsewhere.
"""

from __future__ import annotations

import base64
import fnmatch
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

_SERIES = re.compile(r"/dicom-web/studies/([^/]+)/series")
_RETRIEVE = re.compile(r"/dicom-web/studies/([^/]+)/series/([^/]+)")

#: QIDO-RS keys the fake can match on, and the tags they match.
_KEYS = {"PatientName": "00100010", "PatientID": "00100020",
         "AccessionNumber": "00080050", "ModalitiesInStudy": "00080061",
         "StudyDate": "00080020"}


def _values(study: dict, tag: str) -> list[str]:
    values = study.get(tag, {}).get("Value", [])
    return [v["Alphabetic"] if isinstance(v, dict) else str(v) for v in values]


def _matches(study: dict, query: dict[str, str]) -> bool:
    for key, tag in _KEYS.items():
        wanted = query.get(key)
        if not wanted:
            continue
        values = _values(study, tag)
        if key == "StudyDate":
            first, _, last = wanted.partition("-")
            last = last if "-" in wanted else first
            if not any((not first or v >= first) and (not last or v <= last) for v in values):
                return False
        elif key == "ModalitiesInStudy":
            if wanted not in values:
                return False
        elif not any(fnmatch.fnmatchcase(v.upper(), wanted.upper()) for v in values):
            return False
    return True


def study(uid: str, patient: str = "", patient_id: str = "", date: str = "",
          modalities: tuple[str, ...] = (), description: str = "", accession: str = "",
          series: int = 1, images: int = 1, **extra) -> dict:
    """One study as a QIDO-RS search answers it, in DICOM JSON."""
    data = {
        "0020000D": {"vr": "UI", "Value": [uid]},
        "00100010": {"vr": "PN", "Value": [{"Alphabetic": patient}]} if patient
        else {"vr": "PN"},
        "00100020": {"vr": "LO", "Value": [patient_id]},
        "00080020": {"vr": "DA", "Value": [date]},
        "00080061": {"vr": "CS", "Value": list(modalities)},
        "00081030": {"vr": "LO", "Value": [description]},
        "00080050": {"vr": "SH", "Value": [accession]},
        "00201206": {"vr": "IS", "Value": [series]},
        "00201208": {"vr": "IS", "Value": [images]},
    }
    for tag, (vr, value) in extra.items():
        data[tag] = {"vr": vr, "Value": [value]}
    return data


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
        #: The images WADO-RS sends: study UID -> series UID -> DICOM files' bytes.
        self.instances: dict[str, dict[str, list[bytes]]] = {}
        #: What the series listing says of a series: UID -> (modality, description).
        self.series_info: dict[str, tuple[str, str]] = {}
        #: Studies whose series listing fails, with the status to answer.
        self.fail_listing: dict[str, int] = {}
        #: Series whose retrieve fails, with the status to answer.
        self.fail_series: dict[str, int] = {}
        #: The series retrieved, in order.
        self.retrieved: list[str] = []
        #: How long to wait after sending each image of a series.
        self.part_delay_s = 0.0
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
                retrieve = _RETRIEVE.fullmatch(parts.path)
                if retrieve:
                    return self._retrieve(*(unquote(g) for g in retrieve.groups()))
                listing = _SERIES.fullmatch(parts.path)
                if listing:
                    return self._series(unquote(listing.group(1)))
                if parts.path != "/dicom-web/studies":
                    return self._answer(404, b"", "text/plain")
                if not fake.studies:
                    return self._answer(204, b"", "application/dicom+json")
                query = {k: v[0] for k, v in parse_qs(parts.query).items()}
                offset = int(query.get("offset", "0"))
                limit = int(query.get("limit", "100"))
                found = [s for s in fake.studies if _matches(s, query)]
                body = json.dumps(found[offset:offset + limit]).encode()
                self._answer(200, body, "application/dicom+json")

            def _series(self, study_uid):
                if study_uid in fake.fail_listing:
                    return self._answer(fake.fail_listing[study_uid], b"", "text/plain")
                series = fake.instances.get(study_uid)
                if series is None:
                    return self._answer(404, b"", "text/plain")
                listed = []
                for number, (uid, files) in enumerate(series.items(), start=1):
                    one = {"0020000E": {"vr": "UI", "Value": [uid]},
                           "00200011": {"vr": "IS", "Value": [number]},
                           "00201209": {"vr": "IS", "Value": [len(files)]}}
                    modality, description = fake.series_info.get(uid, ("", ""))
                    if modality:
                        one["00080060"] = {"vr": "CS", "Value": [modality]}
                    if description:
                        one["0008103E"] = {"vr": "LO", "Value": [description]}
                    listed.append(one)
                body = json.dumps(listed)
                self._answer(200, body.encode(), "application/dicom+json")

            def _retrieve(self, study_uid, series_uid):
                if series_uid in fake.fail_series:
                    return self._answer(fake.fail_series[series_uid], b"", "text/plain")
                files = fake.instances.get(study_uid, {}).get(series_uid)
                if files is None:
                    return self._answer(404, b"", "text/plain")
                boundary = b"fake-boundary-7f3a"
                head = b"--" + boundary + b"\r\nContent-Type: application/dicom\r\n\r\n"
                tail = b"--" + boundary + b"--\r\n"
                # Sent a part at a time, never joined: memory tests measure
                # the client, not this server.
                length = sum(len(head) + len(data) + 2 for data in files) + len(tail)
                fake.retrieved.append(series_uid)
                self.send_response(200)
                self.send_header("Content-Type", 'multipart/related; type="application/dicom"; '
                                                 f"boundary={boundary.decode()}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                try:
                    for data in files:
                        self.wfile.write(head)
                        self.wfile.write(data)
                        self.wfile.write(b"\r\n")
                        self.wfile.flush()
                        if fake.part_delay_s:
                            time.sleep(fake.part_delay_s)
                    self.wfile.write(tail)
                except (BrokenPipeError, ConnectionResetError):
                    pass                # the client stopped reading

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
