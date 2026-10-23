"""Study and series grouping of a folder's files (D6, SRS-079).

Reads the header of every file under a folder, subfolders included, without
its pixel data, and groups the DICOM files by patient, study and series, as
the explorer's Studies view lists them. Files that are not DICOM (images and
PDFs) and files that cannot be read are kept in lists of their own, never
dropped.

What was read is kept in a :class:`HeaderIndex` by path, with each file's
size and modification time, so that reading the folder again reads only the
files that changed. Nothing here touches Qt; the explorer runs
:func:`scan_folder` on a thread of its own.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

import pydicom

from dicomviewer.core.paths import DICOM, file_kind, is_browsable, natural_key
from dicomviewer.pacs.query import series_type

#: What a file is, as the Studies view groups it.
DICOM_FILE, OTHER_FILE, UNREADABLE = "dicom", "other", "unreadable"
#: The elements read from each file: all the grouping needs, and no more.
TAGS = ["PatientID", "PatientName", "StudyInstanceUID", "StudyDate", "StudyTime",
        "StudyDescription", "SeriesInstanceUID", "SeriesNumber", "SeriesDescription",
        "Modality", "InstanceNumber", "SOPClassUID"]
#: How often, at most, a scan reports what it has read.
REPORT_EVERY_S = 0.1
#: What a missing value is shown as.
NO_DESCRIPTION, NO_DATE, NO_NAME = "(no description)", "(no date)", "(no name)"


@dataclass(frozen=True)
class FileHeader:
    """What one file's header says, as far as the grouping needs."""

    path: str
    size: int
    mtime: int
    kind: str = DICOM_FILE
    patient_id: str = ""
    patient_name: str = ""
    study_uid: str = ""
    study_date: str = ""
    study_time: str = ""
    study_description: str = ""
    series_uid: str = ""
    series_number: int | None = None
    series_description: str = ""
    modality: str = ""
    instance_number: int | None = None


def _text(ds, keyword: str) -> str:
    try:
        return str(ds.get(keyword, "") or "").strip()
    except Exception:           # noqa: BLE001 - a value lenient reading let through
        return ""


def _number(ds, keyword: str) -> int | None:
    try:
        value = ds.get(keyword)
        return int(value) if value not in (None, "") else None
    except Exception:           # noqa: BLE001 - not a number after all
        return None


def read_header(path: str, size: int = -1, mtime: int = 0) -> FileHeader:
    """The header of *path*: its patient, study and series, never its pixels.

    An image or a PDF is OTHER_FILE; a file that cannot be read as DICOM, or
    holds none of the UIDs a DICOM file has, is UNREADABLE.
    """
    if file_kind(path) != DICOM:
        return FileHeader(path, size, mtime, OTHER_FILE)
    try:
        ds = pydicom.dcmread(path, force=True, stop_before_pixels=True,
                             specific_tags=TAGS)
    except Exception:           # noqa: BLE001 - any reason at all: not readable
        return FileHeader(path, size, mtime, UNREADABLE)
    meta = getattr(ds, "file_meta", None)
    if not (_text(ds, "StudyInstanceUID") or _text(ds, "SeriesInstanceUID")
            or _text(ds, "SOPClassUID")
            or (meta is not None and _text(meta, "MediaStorageSOPClassUID"))):
        return FileHeader(path, size, mtime, UNREADABLE)
    return FileHeader(
        path, size, mtime, DICOM_FILE,
        patient_id=_text(ds, "PatientID"), patient_name=_text(ds, "PatientName"),
        study_uid=_text(ds, "StudyInstanceUID"), study_date=_text(ds, "StudyDate"),
        study_time=_text(ds, "StudyTime"), study_description=_text(ds, "StudyDescription"),
        series_uid=_text(ds, "SeriesInstanceUID"),
        series_number=_number(ds, "SeriesNumber"),
        series_description=_text(ds, "SeriesDescription"),
        modality=_text(ds, "Modality"), instance_number=_number(ds, "InstanceNumber"))


# ── Reading a folder ─────────────────────────────────────────────────────────

class HeaderIndex:
    """The headers read so far, by path, each with its file's size and time."""

    def __init__(self, headers=()):
        self._by_path: dict[str, FileHeader] = {h.path: h for h in headers}

    def __len__(self) -> int:
        return len(self._by_path)

    def get(self, path: str, size: int, mtime: int) -> FileHeader | None:
        """The header kept for *path*, if the file has not changed since."""
        header = self._by_path.get(path)
        if header is not None and header.size == size and header.mtime == mtime:
            return header
        return None

    def put(self, header: FileHeader):
        self._by_path[header.path] = header

    def copy(self) -> "HeaderIndex":
        return HeaderIndex(self._by_path.values())

    def update(self, headers):
        for header in headers:
            self.put(header)


def list_files(folder: str, cancelled=lambda: False, found=None) -> list[tuple[str, int, int]]:
    """Every file under *folder* the strip would offer, subfolders included,
    as (path, size, modification time); dot-files and dot-folders left out.

    *found*, given, is told how many were found so far as the listing goes.
    """
    files: list[tuple[str, int, int]] = []
    stack = [folder]
    last = time.monotonic()
    while stack and not cancelled():
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                listed = sorted(entries, key=lambda e: natural_key(e.name))
        except OSError:
            continue
        folders = []
        for entry in listed:
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    folders.append(entry.path)
                elif entry.is_file() and is_browsable(entry.name):
                    stat = entry.stat()
                    files.append((entry.path, stat.st_size, stat.st_mtime_ns))
            except OSError:
                continue
        stack.extend(reversed(folders))
        if found is not None and time.monotonic() - last >= REPORT_EVERY_S:
            last = time.monotonic()
            found(len(files))
    return files


def scan_folder(folder: str, index: HeaderIndex, cancelled=lambda: False,
                listed=None, read=None) -> list[FileHeader]:
    """Read the header of every file under *folder*; return them all.

    A file *index* already holds, unchanged, is not read again. *listed* is
    told how many files were found while listing (``listed(n)``), and *read*
    is given the headers read since it was last called, with how many of how
    many are done (``read(headers, done, total)``). Cancelled, it returns
    what it had read.
    """
    files = list_files(folder, cancelled, listed)
    total = len(files)
    if listed is not None:
        listed(total)
    headers: list[FileHeader] = []
    batch: list[FileHeader] = []
    last = time.monotonic()
    for done, (path, size, mtime) in enumerate(files, 1):
        if cancelled():
            break
        header = index.get(path, size, mtime) or read_header(path, size, mtime)
        headers.append(header)
        batch.append(header)
        if read is not None and (time.monotonic() - last >= REPORT_EVERY_S or done == total):
            last = time.monotonic()
            read(batch, done, total)
            batch = []
    if read is not None and batch:
        read(batch, len(headers), total)
    return headers


# ── Grouping ─────────────────────────────────────────────────────────────────

def show_date(text: str) -> str:
    """A DICOM date as YYYY-MM-DD; as it is if it is not one."""
    digits = text.strip()
    if len(digits) == 8 and digits.isdigit():
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"
    return digits


def _file_order(header: FileHeader):
    return (header.instance_number is None, header.instance_number or 0,
            natural_key(os.path.basename(header.path)), header.path)


@dataclass(frozen=True)
class SeriesGroup:
    """One series: its files in Instance Number order, then by name."""

    key: str
    uid: str
    number: int | None
    description: str
    modality: str
    files: tuple[str, ...]

    @property
    def kind(self) -> str:
        """Its scan type, as the PACS page names them (SRS-065)."""
        return series_type(self.modality, self.description)

    @property
    def label(self) -> str:
        """The row's text: "4 · CT Chest"."""
        description = self.description or NO_DESCRIPTION
        return f"{self.number} · {description}" if self.number is not None else description

    @property
    def caption(self) -> str:
        """Its name in the strip and the scope chip: the description, or its number."""
        if self.description:
            return self.description
        return f"Series {self.number}" if self.number is not None else "Series"

    @property
    def detail(self) -> str:
        """Under the chip's name: "Series 4 · 250 files"."""
        count = f"{len(self.files)} file{'' if len(self.files) == 1 else 's'}"
        return f"Series {self.number} · {count}" if self.number is not None else count


@dataclass(frozen=True)
class StudyGroup:
    """One study and its series, by series number."""

    key: str
    uid: str
    date: str
    time: str
    description: str
    series: tuple[SeriesGroup, ...]

    @property
    def label(self) -> str:
        """The row's text: "2026-10-01 · CT Chest"."""
        date = show_date(self.date) or NO_DATE
        return f"{date} · {self.description or NO_DESCRIPTION}"

    @property
    def modalities(self) -> tuple[str, ...]:
        seen: list[str] = []
        for one in self.series:
            if one.modality and one.modality not in seen:
                seen.append(one.modality)
        return tuple(seen)

    @property
    def detail(self) -> str:
        """The row's right side: "CT · 3 series"."""
        count = f"{len(self.series)} series"
        return " · ".join(p for p in (", ".join(self.modalities), count) if p)

    @property
    def caption(self) -> str:
        return self.description or NO_DESCRIPTION

    def kinds(self) -> list[tuple[str, tuple[SeriesGroup, ...]]]:
        """Its series by scan type, in the order of each type's first series;
        only worth showing when there is more than one."""
        groups: dict[str, list[SeriesGroup]] = {}
        for one in self.series:
            groups.setdefault(one.kind, []).append(one)
        return [(kind, tuple(members)) for kind, members in groups.items()]

    @property
    def files(self) -> tuple[str, ...]:
        return tuple(f for one in self.series for f in one.files)


@dataclass(frozen=True)
class PatientGroup:
    """One patient, by Patient ID (else name), and their studies, newest first."""

    key: str
    patient_id: str
    name: str
    names: tuple[str, ...]
    studies: tuple[StudyGroup, ...]

    @property
    def label(self) -> str:
        """The row's text: "Doe^Jane · S-000103"."""
        return " · ".join(p for p in (self.name or NO_NAME, self.patient_id) if p)

    @property
    def warning(self) -> str:
        """Said under the patient when one ID has more than one name."""
        if self.patient_id and len(self.names) > 1:
            return f"{self.patient_id} has {len(self.names)} patient names"
        return ""


@dataclass(frozen=True)
class Grouping:
    """A folder's files grouped: the patients, and the files not grouped."""

    patients: tuple[PatientGroup, ...] = ()
    others: tuple[str, ...] = ()
    unreadable: tuple[str, ...] = ()
    _by_key: dict = field(default_factory=dict, compare=False, repr=False)
    _series_of: dict = field(default_factory=dict, compare=False, repr=False)

    @property
    def studies(self) -> tuple[StudyGroup, ...]:
        return tuple(s for p in self.patients for s in p.studies)

    def find(self, key: str):
        """The patient, study or series with *key*, or None."""
        return self._by_key.get(key)

    def series_of(self, path: str) -> SeriesGroup | None:
        """The series *path* is in, or None."""
        return self._by_key.get(self._series_of.get(path))

    def study_of(self, series: SeriesGroup) -> StudyGroup | None:
        return next((s for s in self.studies if series in s.series), None)

    def study_with_uid(self, uid: str) -> StudyGroup | None:
        return next((s for s in self.studies if s.uid == uid), None)

    @property
    def is_empty(self) -> bool:
        return not (self.patients or self.others or self.unreadable)

    def summary(self) -> str:
        """"3 patients, 4 studies"."""
        patients, studies = len(self.patients), len(self.studies)
        if not patients:
            return "no DICOM files"
        return (f"{patients} patient{'' if patients == 1 else 's'}, "
                f"{studies} stud{'y' if studies == 1 else 'ies'}")


def _newest_first(study: StudyGroup):
    return (not study.date, _inverted(study.date), _inverted(study.time),
            study.description.casefold(), study.uid)


def _inverted(text: str):
    """Sorts *text* backwards: newest first, by its characters."""
    return tuple(-ord(c) for c in text)


def group(headers) -> Grouping:
    """Group *headers* by patient, study and series.

    Patients are grouped by Patient ID, else by name, and sorted by name;
    studies by Study Instance UID, newest first; series by Series Instance
    UID, by number. Images and PDFs, and files that could not be read, are
    listed apart, by name.
    """
    patients: dict[str, dict] = {}
    others, unreadable = [], []
    for header in headers:
        if header.kind == OTHER_FILE:
            others.append(header.path)
            continue
        if header.kind == UNREADABLE:
            unreadable.append(header.path)
            continue
        pkey = header.patient_id or "\0" + header.patient_name
        patient = patients.setdefault(pkey, {"id": header.patient_id, "names": {},
                                             "studies": {}})
        if header.patient_name:
            names = patient["names"]
            names[header.patient_name] = names.get(header.patient_name, 0) + 1
        study = patient["studies"].setdefault(header.study_uid, {
            "date": header.study_date, "time": header.study_time,
            "description": header.study_description, "series": {}})
        series = study["series"].setdefault(header.series_uid, {
            "number": header.series_number, "description": header.series_description,
            "modality": header.modality, "files": []})
        series["files"].append(header)

    by_key: dict[str, object] = {}
    series_of: dict[str, str] = {}
    built = []
    for pkey, patient in patients.items():
        studies = []
        for study_uid, study in patient["studies"].items():
            skey = f"study\0{pkey}\0{study_uid}"
            members = []
            for series_uid, series in study["series"].items():
                rkey = f"series\0{pkey}\0{study_uid}\0{series_uid}"
                files = tuple(h.path for h in sorted(series["files"], key=_file_order))
                one = SeriesGroup(rkey, series_uid, series["number"], series["description"],
                                  series["modality"], files)
                by_key[rkey] = one
                for path in files:
                    series_of[path] = rkey
                members.append(one)
            members.sort(key=lambda s: (s.number is None, s.number or 0,
                                        s.description.casefold(), s.uid))
            one = StudyGroup(skey, study_uid, study["date"], study["time"],
                             study["description"], tuple(members))
            by_key[skey] = one
            studies.append(one)
        studies.sort(key=_newest_first)
        # The name most of their files give comes first, and is the row's.
        counts = patient["names"]
        names = tuple(sorted(counts, key=lambda n: -counts[n]))
        name = names[0] if names else ""
        one = PatientGroup(f"patient\0{pkey}", patient["id"], name, names, tuple(studies))
        by_key[one.key] = one
        built.append(one)
    built.sort(key=lambda p: (not p.name, p.name.casefold(), p.patient_id))
    by_name = lambda path: (natural_key(os.path.basename(path)), path)
    return Grouping(tuple(built), tuple(sorted(others, key=by_name)),
                    tuple(sorted(unreadable, key=by_name)), by_key, series_of)
