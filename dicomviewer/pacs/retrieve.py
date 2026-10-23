"""Fetching a study's images from a PACS into a temporary folder.

The viewer opens files, so a study is written out before it is shown: every
series, by WADO-RS, into a folder of its own under one temporary folder per
window. Nothing is kept: the window deletes that folder when it closes, and
the process at exit if the window did not (``PACS_ACCESS.md`` §4.4 and §5:
no cache of patient data on disk until the product owner says otherwise).

A study is shown only once all of it is on disk. Files are written under a
``.part`` name and renamed when whole; if any series fails, or the user
cancels, the study's folder is deleted, so a half-retrieved study is never
opened.
"""

from __future__ import annotations

import atexit
import io
import os
import re
import shutil
import tempfile
from pathlib import Path

import pydicom

from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError

log = get_logger(__name__)

#: What the temporary folders' names start with.
FOLDER_PREFIX = "dicomviewer-pacs-"


class RetrieveCancelled(Exception):
    """The user cancelled while the study was being fetched."""


def _number(dataset: dict, tag: str) -> int | None:
    element = dataset.get(tag)
    values = element.get("Value") if isinstance(element, dict) else None
    try:
        return int(float(values[0])) if values else None
    except (TypeError, ValueError):
        return None


def _text(dataset: dict, tag: str) -> str:
    element = dataset.get(tag)
    values = element.get("Value") if isinstance(element, dict) else None
    return str(values[0]) if values else ""


def _instance_number(data: bytes) -> int | None:
    try:
        ds = pydicom.dcmread(io.BytesIO(data), stop_before_pixels=True,
                             specific_tags=["InstanceNumber"])
        return int(ds.InstanceNumber) if "InstanceNumber" in ds else None
    except Exception:           # the file is opened later, and says so then
        return None


class RetrievedStudies:
    """The temporary folder a window's retrieved studies are written to."""

    def __init__(self):
        self._root: Path | None = None
        self._count = 0

    @property
    def root(self) -> Path | None:
        return self._root

    def new_folder(self, name: str) -> Path:
        """An empty folder for one study, named after *name* where it can be."""
        if self._root is None:
            # mkdtemp makes it readable by this user only.
            self._root = Path(tempfile.mkdtemp(prefix=FOLDER_PREFIX))
            atexit.register(shutil.rmtree, self._root, True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")[:60] or "study"
        self._count += 1                    # numbered in the order opened
        folder = self._root / f"{self._count:02d}-{safe}"
        folder.mkdir()
        return folder

    def discard(self):
        """Delete every study retrieved, as the window closes."""
        if self._root is not None:
            shutil.rmtree(self._root, ignore_errors=True)
            self._root = None


def retrieve_study(client: DicomWebClient, study_uid: str, folder: Path,
                   progress=None) -> list[str]:
    """Write every image of the study into *folder*; return the files, sorted.

    *progress(done, total)* is called as series arrive (*total* is what the
    server said to expect, or 0) and may raise RetrieveCancelled. On any
    failure *folder* is deleted and the error raised.
    """
    try:
        series = client.series_of(study_uid)
        if not series:
            raise DicomWebError("The server lists no series in this study.")
        series.sort(key=lambda s: (_number(s, "00200011") is None,
                                   _number(s, "00200011") or 0))
        total = sum(_number(s, "00201209") or 0 for s in series)
        done = 0
        if progress:
            progress(done, total)
        for index, dataset in enumerate(series, start=1):
            series_uid = _text(dataset, "0020000E")
            if not series_uid:
                continue
            number = _number(dataset, "00200011")
            label = f"{number if number is not None else index:04d}"
            for position, data in enumerate(client.retrieve_series(study_uid, series_uid),
                                            start=1):
                instance = _instance_number(data)
                name = f"{label}-{instance if instance is not None else position:05d}"
                path = folder / f"{name}.dcm"
                while path.exists():            # two with one number
                    name += "b"
                    path = folder / f"{name}.dcm"
                part = path.with_suffix(".part")
                part.write_bytes(data)
                os.replace(part, path)
                done += 1
            if progress:
                progress(done, max(total, done))
        files = sorted(str(p) for p in folder.glob("*.dcm"))
        if not files:
            raise DicomWebError("The server sent no images for this study.")
        return files
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
