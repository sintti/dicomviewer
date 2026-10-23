"""A DICOMweb client: QIDO-RS study search, and later WADO-RS retrieve.

Standard library only (``urllib.request``), so reaching a PACS adds no HTTP
library to the bundle. Every failure is turned into a :class:`DicomWebError`
whose message a user can act on: a wrong password, a wrong address, a server
that is down, a certificate that cannot be checked. Nothing here touches a
widget; the window runs it off the UI thread.
"""

from __future__ import annotations

import base64
import json
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import quote, urlencode, urlsplit

from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.query import INCLUDE_FIELDS, Study, StudyQuery, study_from_json

log = get_logger(__name__)

#: How long to wait for a server before saying it did not answer, in seconds.
TIMEOUT_S = 10.0
#: What a QIDO-RS search answers in.
DICOM_JSON = "application/dicom+json"
#: What a WADO-RS retrieve answers in: one DICOM file per part.
MULTIPART_DICOM = 'multipart/related; type="application/dicom"'


class DicomWebError(Exception):
    """A request failed; the message says why in words a user can act on."""


def split_multipart(content_type: str, body: bytes) -> list[bytes]:
    """The parts of a ``multipart/related`` answer, headers taken off.

    Raises DicomWebError if the answer is not multipart, or a part is not
    DICOM (``application/dicom``; a part without a type is taken as DICOM).
    """
    kind, _, params = content_type.partition(";")
    boundary = ""
    for param in params.split(";"):
        name, _, value = param.strip().partition("=")
        if name.lower() == "boundary":
            boundary = value.strip().strip('"')
    if kind.strip().lower() != "multipart/related" or not boundary:
        raise DicomWebError("The server answered, but not with DICOM files "
                            f"({kind.strip() or 'no content type'}).")
    # A delimiter is CRLF, "--" and the boundary; the first may open the body.
    delimiter = b"\r\n--" + boundary.encode("latin-1")
    parts = []
    for chunk in (b"\r\n" + body).split(delimiter)[1:]:
        if chunk.startswith(b"--"):
            break                           # the closing delimiter
        head, sep, data = chunk.partition(b"\r\n\r\n")
        if not sep:
            raise DicomWebError("The server's answer was cut short.")
        part_type = ""
        for line in head.decode("latin-1").split("\r\n"):   # the first is empty
            name, _, value = line.partition(":")
            if name.strip().lower() == "content-type":
                part_type = value.split(";")[0].strip().lower()
        if part_type not in ("", "application/dicom"):
            raise DicomWebError(f"The server sent {part_type} instead of a DICOM file.")
        parts.append(data)
    return parts


class RedirectRefused(urllib.error.URLError):
    """The server sent the request somewhere else; the login must not follow."""

    def __init__(self, target: str):
        super().__init__(f"redirected to {target}")
        self.target = target


def _origin(url: str) -> tuple[str, str, int | None]:
    parts = urlsplit(url)
    port = parts.port or {"http": 80, "https": 443}.get(parts.scheme)
    return parts.scheme, (parts.hostname or "").lower(), port


class _SameOriginRedirects(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to the same scheme, host and port.

    urllib copies every header, the login among them, to wherever a redirect
    points; to another host, or from https to http, that hands the password
    to whoever answers there. Such a redirect is refused, and the user told
    the address the server pointed to.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _origin(newurl) != _origin(req.full_url):
            raise RedirectRefused(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener() -> urllib.request.OpenerDirector:
    """urllib's usual handlers, proxies and certificate checks included, with
    redirects kept to the server's own origin."""
    return urllib.request.build_opener(
        _SameOriginRedirects(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()))


class DicomWebClient:
    """Talks to one DICOMweb server at *url*, logging in as *user* if given."""

    def __init__(self, url: str, user: str = "", password: str = "",
                 timeout: float = TIMEOUT_S):
        self.url = url.rstrip("/")
        self.user = user
        self._password = password
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": DICOM_JSON, "User-Agent": "DICOM Viewer"}
        if self.user:
            token = base64.b64encode(f"{self.user}:{self._password}".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
        return headers

    def _get(self, path: str, params: dict | None, accept: str) -> tuple[str, bytes]:
        """GET *path*; return the answer's content type and body."""
        url = f"{self.url}/{path}"
        if params:
            url += "?" + urlencode(params)
        headers = self._headers()
        headers["Accept"] = accept
        request = urllib.request.Request(url, headers=headers)
        try:
            with _opener().open(request, timeout=self.timeout) as answer:
                if answer.status == 204:
                    return "", b""
                return answer.headers.get("Content-Type", ""), answer.read()
        except Exception as e:
            raise DicomWebError(describe(e, self.timeout)) from e

    def _get_json(self, path: str, params: dict | None = None):
        """GET *path* and return its DICOM JSON: a list, or [] for No Content."""
        _kind, body = self._get(path, params, DICOM_JSON)
        try:
            result = json.loads(body) if body.strip() else []
        except ValueError as e:
            raise DicomWebError(
                "The server answered, but not with DICOMweb search results. "
                "Check that the address is the DICOMweb root, for example "
                "…/dicom-web.") from e
        if not isinstance(result, list):
            raise DicomWebError("The server answered, but not with DICOMweb search results.")
        return result

    def test(self) -> str:
        """Search for one study, to show the address and login work."""
        self._get_json("studies", {"limit": 1})
        return "Connected"

    def search_studies(self, params: dict[str, str], offset: int, limit: int) -> list[dict]:
        """One page of a QIDO-RS study search: DICOM JSON datasets."""
        query = dict(params)
        query["includefield"] = ",".join(INCLUDE_FIELDS)
        query["offset"] = str(offset)
        query["limit"] = str(limit)
        return self._get_json("studies", query)


    def series_of(self, study_uid: str) -> list[dict]:
        """A study's series, as QIDO-RS lists them: DICOM JSON datasets."""
        return self._get_json(f"studies/{quote(study_uid, safe='')}/series",
                              {"includefield": "SeriesDescription"})

    def retrieve_series(self, study_uid: str, series_uid: str) -> list[bytes]:
        """Every instance of a series, by WADO-RS, each as a DICOM file's bytes."""
        kind, body = self._get(
            f"studies/{quote(study_uid, safe='')}/series/{quote(series_uid, safe='')}",
            None, MULTIPART_DICOM)
        return split_multipart(kind, body)


@dataclass(frozen=True)
class SearchPage:
    """One page fetched: the studies new to the search, and where each
    patient key's next page starts (a key with no more is left out)."""

    studies: list[Study]
    offsets: dict[str | None, int]


class StudySearch:
    """A study search read a page at a time.

    Each page asks the server for up to *page_size* more studies on every
    patient key the query needs (name and ID), and keeps the ones not seen
    before. :attr:`has_more` stays true while any key's last page was full.

    :meth:`fetch` makes the requests and changes nothing, so it can run off
    the UI thread, and a page whose answer is not wanted (the user stopped
    waiting) is simply never committed and is asked for again next time.
    :meth:`commit` takes a fetched page in, on the UI thread.
    """

    def __init__(self, client: DicomWebClient, query: StudyQuery, page_size: int = 50):
        self.client = client
        self.query = query
        self.page_size = page_size
        self._offsets: dict[str | None, int] = {key: 0 for key in query.patient_keys()}
        self._seen: set[str] = set()

    @property
    def has_more(self) -> bool:
        return bool(self._offsets)

    def snapshot(self) -> tuple[dict[str | None, int], frozenset[str]]:
        """Where the search stands, copied: take it on the UI thread, where
        :meth:`commit` runs, and hand it to :meth:`fetch`."""
        return dict(self._offsets), frozenset(self._seen)

    def fetch(self, state=None) -> SearchPage:
        """The page after *state* (a :meth:`snapshot`; now, if None)."""
        offsets, seen = state if state is not None else self.snapshot()
        pages = {key: self.client.search_studies(self.query.params(key), offset,
                                                 self.page_size)
                 for key, offset in offsets.items()}
        found: dict[str, Study] = {}
        after: dict[str | None, int] = {}
        for key, datasets in pages.items():
            if len(datasets) >= self.page_size:
                after[key] = offsets[key] + len(datasets)
            for dataset in datasets:
                study = study_from_json(dataset)
                if study is not None and study.uid not in seen:
                    found.setdefault(study.uid, study)
        return SearchPage(list(found.values()), after)

    def commit(self, page: SearchPage) -> list[Study]:
        """Move the search on past *page*; return its studies."""
        self._offsets = dict(page.offsets)
        self._seen.update(study.uid for study in page.studies)
        return page.studies

    def next_page(self) -> list[Study]:
        """Fetch and commit the next page. If a request fails, nothing moves
        on, so asking again asks for the same page."""
        return self.commit(self.fetch())


def describe(error: Exception, timeout: float = TIMEOUT_S) -> str:
    """What went wrong with a request, as a sentence for the user."""
    log.info("DICOMweb request failed: %s: %s", type(error).__name__, error)
    if isinstance(error, urllib.error.HTTPError):
        code = error.code
        if code == 401:
            return "The server did not accept the user name or password (401)."
        if code == 403:
            return "The server does not let this user search it (403)."
        if code == 400:
            return ("The server did not accept the search (400). It may not support "
                    "one of the fields; try with fewer.")
        if code == 404:
            return ("There is no DICOMweb service at this address (404). Check the "
                    "path, for example …/dicom-web.")
        if 500 <= code < 600:
            return f"The server had a problem of its own ({code} {error.reason})."
        return f"The server refused the request ({code} {error.reason})."
    if isinstance(error, RedirectRefused):
        return (f"The server sent the request on to {error.target}. The login is not "
                f"sent there; if that is the server, use that address instead.")
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, ssl.SSLCertVerificationError):
        return f"The server's certificate could not be verified: {reason.verify_message}."
    if isinstance(reason, ssl.SSLError):
        return f"A secure connection could not be made ({reason.reason or reason})."
    if isinstance(reason, socket.gaierror):
        return "The server's name could not be found. Check the address."
    if isinstance(reason, ConnectionRefusedError):
        return "Nothing answered at that address and port. Is the server running?"
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return f"The server did not answer within {timeout:g} seconds."
    if isinstance(reason, OSError):
        return f"The server could not be reached ({reason.strerror or reason})."
    return f"The server could not be reached ({reason})."
