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
import contextlib
import os
import re
import shutil
import tempfile
import time
import zlib
from pathlib import Path

import pydicom

from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError
from dicomviewer.pacs.query import Series, series_from_json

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
            handle.seek(0)          # locking() locks from where the file is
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
        #: Each study's folder, by study UID: a study opened again reuses it.
        self._folders: dict[str, Path] = {}
        #: The series retrieved whole, by folder: series UID -> files.
        self._series: dict[Path, dict[str, list[str]]] = {}
        #: Each series' UID and name, by folder and file prefix.
        self._labels: dict[Path, dict[str, tuple[str, str]]] = {}
        #: The server each study folder was retrieved from.
        self._sources: dict[Path, str] = {}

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

    def folder_for(self, study_uid: str, name: str) -> Path:
        """The study's folder: the one it was retrieved to before, or a new one."""
        folder = self._folders.get(study_uid)
        if folder is None or not folder.is_dir():
            folder = self._folders[study_uid] = self.new_folder(name)
        return folder

    def have(self, folder: Path) -> dict[str, list[str]]:
        """The series already retrieved whole into *folder*, by UID."""
        return {uid: files for uid, files in self._series.get(folder, {}).items()
                if all(os.path.exists(f) for f in files)}

    def taken(self, folder: Path) -> dict[str, str]:
        """The file prefixes in use in *folder*, and whose series each is."""
        return {prefix: uid for prefix, (uid, _name) in self._labels.get(folder, {}).items()}

    def keep(self, folder: Path, series: list[Series], files: dict[str, list[str]],
             source: str = ""):
        """Record that *files* hold these series, whole, from server *source*."""
        self._series.setdefault(folder, {}).update(files)
        labels = self._labels.setdefault(folder, {})
        for one in series:
            if files.get(one.uid):
                labels[self.series_key(files[one.uid][0])] = (one.uid, one.label)
        if source:
            self._sources[folder] = source

    def source_of(self, path: str) -> str | None:
        """The server *path* was retrieved from, if it is a retrieved file."""
        return self._sources.get(Path(path).parent) if self.holds(path) else None

    @staticmethod
    def series_key(path: str) -> str:
        """The prefix *path* shares with the other files of its series."""
        return Path(path).name.split("-", 1)[0]

    def series_label_of(self, path: str) -> str | None:
        """What the series *path* belongs to is called, if it was retrieved."""
        found = self._labels.get(Path(path).parent, {}).get(self.series_key(path))
        return found[1] if found else None

    def holds(self, path: str) -> bool:
        """Whether *path* is a retrieved file, in this window's folder."""
        return self._root is not None and Path(path).parent.parent == self._root

    def discard(self):
        """Delete every study retrieved, as the window closes."""
        if self._lock is not None:
            self._lock.close()              # which lets the lock go
            self._lock = None
        if self._root is not None:
            shutil.rmtree(self._root, ignore_errors=True)
            self._root = None
        self._folders.clear()
        self._series.clear()
        self._labels.clear()
        self._sources.clear()


def series_label(series: Series, taken: dict[str, str] | None = None) -> str:
    """The prefix a series' files share: its number, so files sort in
    series order, or a mark from its UID, after the numbered ones. A number
    *taken* by another series of the study (prefix -> UID) gets the mark
    too, so two series never share a prefix."""
    mark = f"x{zlib.crc32(series.uid.encode()) & 0xFFFF:04x}"
    if series.number is None:
        return mark
    label = f"{series.number:04d}"
    if taken and taken.get(label, series.uid) != series.uid:
        label += mark
    return label


def retrieve(client: DicomWebClient, study_uid: str, folder: Path,
             series: list[Series] | None = None, progress=None, cancelled=None,
             skip=(), taken: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Write the images of *series* (all the study's, if None) into *folder*,
    except those whose UID is in *skip*; return each series' files, sorted.
    *taken* is the file prefixes already used in *folder*, and by which
    series (:func:`series_label`).

    Each image goes to disk as it arrives, a chunk at a time, so a series
    of any size needs the memory of one chunk. *progress(done, total)* is
    called as each image lands (*total* is what the server said to expect,
    or 0). *cancelled()* is asked between chunks; once it says yes, or
    *progress* raises RetrieveCancelled, the retrieve stops. On any failure
    the files this call wrote are deleted (and *folder*, if that leaves it
    empty), and the error raised: what was there before is kept.
    """
    out = None
    written: list[Path] = []
    try:
        if series is None:
            series = [s for s in (series_from_json(d) for d in client.series_of(study_uid))
                      if s is not None]
            if not series:
                raise DicomWebError("The server lists no series in this study.")
        series = sorted((s for s in series if s.uid not in skip),
                        key=lambda s: (s.number is None, s.number or 0))
        total = sum(s.images or 0 for s in series)
        done = 0
        if progress:
            progress(done, total)
        files: dict[str, list[str]] = {}
        taken = dict(taken or {})
        for one in series:
            label = series_label(one, taken)
            taken[label] = one.uid
            mine: list[str] = []
            position = 0
            for kind, value in client.stream_series(study_uid, one.uid):
                if cancelled is not None and cancelled():
                    raise RetrieveCancelled
                if kind == "part":
                    position += 1
                    part = folder / f"{label}-p{position:05d}.part"
                    written.append(part)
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
                    written.append(path)
                    mine.append(str(path))
                    done += 1
                    if progress:
                        progress(done, max(total, done))
            if not mine:
                raise DicomWebError(f"The server sent no images for {one.label}.")
            files[one.uid] = sorted(mine)
        return files
    except BaseException:
        if out is not None:
            out.close()
        for path in written:
            with contextlib.suppress(OSError):
                path.unlink()
        with contextlib.suppress(OSError):
            folder.rmdir()                      # only if nothing else is there
        raise


def retrieve_study(client: DicomWebClient, study_uid: str, folder: Path,
                   progress=None, cancelled=None) -> list[str]:
    """Write every image of the study into *folder*; return the folder's
    files, sorted. As :func:`retrieve`, for the whole study."""
    retrieve(client, study_uid, folder, None, progress, cancelled)
    return sorted(str(p) for p in folder.glob("*.dcm"))
