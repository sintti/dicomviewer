"""A DICOMweb client: QIDO-RS search, and later WADO-RS retrieve.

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
from urllib.parse import urlencode

from dicomviewer.diagnostics import get_logger

log = get_logger(__name__)

#: How long to wait for a server before saying it did not answer, in seconds.
TIMEOUT_S = 10.0
#: What a QIDO-RS search answers in.
DICOM_JSON = "application/dicom+json"


class DicomWebError(Exception):
    """A request failed; the message says why in words a user can act on."""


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

    def _get_json(self, path: str, params: dict | None = None):
        """GET *path* and return its DICOM JSON: a list, or [] for No Content."""
        url = f"{self.url}/{path}"
        if params:
            url += "?" + urlencode(params)
        request = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(request, timeout=self.timeout,
                                        context=ssl.create_default_context()) as answer:
                if answer.status == 204:
                    return []
                body = answer.read()
        except Exception as e:
            raise DicomWebError(describe(e, self.timeout)) from e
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


def describe(error: Exception, timeout: float = TIMEOUT_S) -> str:
    """What went wrong with a request, as a sentence for the user."""
    log.info("DICOMweb request failed: %s: %s", type(error).__name__, error)
    if isinstance(error, urllib.error.HTTPError):
        code = error.code
        if code == 401:
            return "The server did not accept the user name or password (401)."
        if code == 403:
            return "The server does not let this user search it (403)."
        if code == 404:
            return ("There is no DICOMweb service at this address (404). Check the "
                    "path, for example …/dicom-web.")
        if 500 <= code < 600:
            return f"The server had a problem of its own ({code} {error.reason})."
        return f"The server refused the request ({code} {error.reason})."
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
