"""Fetching a study's images from a PACS into a temporary folder.

The viewer opens files, so a study is written out before it is shown: every
series, by WADO-RS, into a folder of its own under one temporary folder per
window. Nothing is kept: the window deletes that folder when it closes, and
the process at exit if the window did not (``PACS_ACCESS.md`` §4.4 and §5:
no cache of patient data on disk until the product owner says otherwise).

A study is shown only once all of it is on disk. Each image is streamed to
a ``.part`` file as it arrives and renamed when whole; if any series fails,
or the user cancels, the study's folder is deleted, so a half-retrieved
study is never opened. A folder a crashed or killed viewer left behind is
deleted the next time a viewer starts (:func:`remove_stale_folders`).
"""

from __future__ import annotations

import atexit
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import pydicom

from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError

log = get_logger(__name__)

#: What the temporary folders' names start with.
FOLDER_PREFIX = "dicomviewer-pacs-"
#: The file in each that a living window holds locked.
LOCK_NAME = ".lock"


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


def _instance_number(path: Path) -> int | None:
    try:
        ds = pydicom.dcmread(path, stop_before_pixels=True, specific_tags=["InstanceNumber"])
        return int(ds.InstanceNumber) if "InstanceNumber" in ds else None
    except Exception:           # the file is opened later, and says so then
        return None


# ── The lock that says a folder is in use ────────────────────────────────────

if os.name == "nt":
    import msvcrt

    def _try_lock(handle) -> bool:
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
else:
    import fcntl

    def _try_lock(handle) -> bool:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def _mine(path: Path) -> bool:
    """Whether *path* belongs to this user (on Windows, the temporary folder
    is the user's own)."""
    return os.name == "nt" or path.stat().st_uid == os.getuid()


def remove_stale_folders(temp_dir: str | None = None, grace_s: float = 60.0) -> list[Path]:
    """Delete the retrieve folders a crashed or killed viewer left behind.

    A window holds a lock on ``.lock`` in its folder while it lives; a
    folder of this user's whose lock can be taken is no one's, and goes. A
    folder without a lock file is left for *grace_s* after it was made, in
    case its window is still starting. Returns the folders deleted.
    """
    removed = []
    for path in Path(temp_dir or tempfile.gettempdir()).glob(FOLDER_PREFIX + "*"):
        try:
            if not path.is_dir() or path.is_symlink() or not _mine(path):
                continue
            lock = path / LOCK_NAME
            if lock.exists():
                with open(lock, "a+b") as handle:
                    if not _try_lock(handle):
                        continue            # a running window's
            elif time.time() - path.stat().st_mtime < grace_s:
                continue
        except OSError:
            continue
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            log.info("Removed a retrieve folder left behind: %s", path.name)
            removed.append(path)
    return removed


class RetrievedStudies:
    """The temporary folder a window's retrieved studies are written to."""

    def __init__(self):
        self._root: Path | None = None
        self._lock = None
        self._count = 0

    @property
    def root(self) -> Path | None:
        return self._root

    def new_folder(self, name: str) -> Path:
        """An empty folder for one study, named after *name* where it can be."""
        if self._root is None:
            # mkdtemp makes it readable by this user only.
            self._root = Path(tempfile.mkdtemp(prefix=FOLDER_PREFIX))
            # Held while the window lives: a viewer starting later leaves it be.
            self._lock = open(self._root / LOCK_NAME, "a+b")
            _try_lock(self._lock)
            atexit.register(shutil.rmtree, self._root, True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")[:60] or "study"
        self._count += 1                    # numbered in the order opened
        folder = self._root / f"{self._count:02d}-{safe}"
        folder.mkdir()
        return folder

    def discard(self):
        """Delete every study retrieved, as the window closes."""
        if self._lock is not None:
            self._lock.close()              # which lets the lock go
            self._lock = None
        if self._root is not None:
            shutil.rmtree(self._root, ignore_errors=True)
            self._root = None


def retrieve_study(client: DicomWebClient, study_uid: str, folder: Path,
                   progress=None, cancelled=None) -> list[str]:
    """Write every image of the study into *folder*; return the files, sorted.

    Each image goes to disk as it arrives, a chunk at a time, so a series
    of any size needs the memory of one chunk. *progress(done, total)* is
    called as each image lands (*total* is what the server said to expect,
    or 0). *cancelled()* is asked between chunks; once it says yes, or
    *progress* raises RetrieveCancelled, the retrieve stops. On any failure
    *folder* is deleted and the error raised.
    """
    out = None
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
            position = 0
            for kind, value in client.stream_series(study_uid, series_uid):
                if cancelled is not None and cancelled():
                    raise RetrieveCancelled
                if kind == "part":
                    position += 1
                    part = folder / f"{label}-{position:05d}.part"
                    out = open(part, "wb")
                elif kind == "data":
                    out.write(value)
                elif kind == "end":
                    out.close()
                    out = None
                    instance = _instance_number(part)
                    name = f"{label}-{instance if instance is not None else position:05d}"
                    path = folder / f"{name}.dcm"
                    while path.exists():        # two with one number
                        name += "b"
                        path = folder / f"{name}.dcm"
                    os.replace(part, path)
                    done += 1
                    if progress:
                        progress(done, max(total, done))
        files = sorted(str(p) for p in folder.glob("*.dcm"))
        if not files:
            raise DicomWebError("The server sent no images for this study.")
        return files
    except BaseException:
        if out is not None:
            out.close()
        shutil.rmtree(folder, ignore_errors=True)
        raise
