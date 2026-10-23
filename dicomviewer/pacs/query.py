"""What a PACS study search asks for, and what each found study says.

A :class:`StudyQuery` is the PACS page's search form as values: patient name
or ID, accession number, modality and a date range. :meth:`StudyQuery.params`
turns it into QIDO-RS query parameters, and :func:`study_from_json` turns one
DICOM JSON result back into a :class:`Study` with the fields the results
table and the study details show. Nothing here makes a request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

#: The attributes asked for beyond those QIDO-RS returns for every study.
INCLUDE_FIELDS = ("StudyDescription", "NumberOfStudyRelatedSeries",
                  "NumberOfStudyRelatedInstances", "InstitutionName")

_DATE = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})")
_SEPARATOR = re.compile(r"^\s*(?:–|—|-|\.\.|to)\s*$", re.IGNORECASE)
DATE_FORMAT_HINT = ("Write a date as YYYY-MM-DD, or a range such as "
                    "2026-10-01 – 2026-10-22; leave either end out for an open range.")


def parse_date_range(text: str) -> tuple[date | None, date | None]:
    """The first and last day *text* names; either may be None (open).

    One date is that day; "2026-10-01 –" is from that day on, "– 2026-10-22"
    up to it. Raises ValueError, with :data:`DATE_FORMAT_HINT`, otherwise.
    """
    text = text.strip()
    if not text:
        return None, None
    found = list(_DATE.finditer(text))
    try:
        days = [date(int(m[1]), int(m[2]), int(m[3])) for m in found]
    except ValueError:
        raise ValueError(f"There is no such date. {DATE_FORMAT_HINT}") from None
    pieces = []          # the text before, between and after the dates
    at = 0
    for m in found:
        pieces.append(text[at:m.start()])
        at = m.end()
    pieces.append(text[at:])
    if len(days) == 1 and not pieces[0].strip() and not pieces[1].strip():
        return days[0], days[0]
    if len(days) == 1 and _SEPARATOR.match(pieces[1]) and not pieces[0].strip():
        return days[0], None
    if len(days) == 1 and _SEPARATOR.match(pieces[0]) and not pieces[1].strip():
        return None, days[0]
    if (len(days) == 2 and not pieces[0].strip() and not pieces[2].strip()
            and _SEPARATOR.match(pieces[1])):
        if days[0] > days[1]:
            raise ValueError("The range ends before it starts. Put the earlier date first.")
        return days[0], days[1]
    raise ValueError(DATE_FORMAT_HINT)


def _dicom_date(day: date | None) -> str:
    return day.strftime("%Y%m%d") if day else ""


@dataclass(frozen=True)
class StudyQuery:
    """The search form's values. Empty means any."""

    patient: str = ""
    accession: str = ""
    modality: str = ""
    first_day: date | None = None
    last_day: date | None = None

    def problem(self) -> str | None:
        """Why this query is too wide to send, or None.

        A PACS holds every patient's studies: a search names a patient, an
        accession number or a date range with a start. A modality alone, or
        a range open at its start, would still list a large share of them.
        """
        if self.patient or self.accession or self.first_day:
            return None
        if self.last_day:
            return ("Add a start date, a patient or an accession number: a range open "
                    "at its start would list nearly every study.")
        if self.modality:
            return (f"Add a patient, an accession number or a study date to search "
                    f"for {self.modality} studies.")
        return "Fill in a patient, an accession number or a study date to search."

    def params(self, patient_key: str | None = None) -> dict[str, str]:
        """QIDO-RS parameters, matching the patient field on *patient_key*.

        The form has one field for a patient's name or ID and QIDO-RS cannot
        ask for either, so the search runs once for each; the name is matched
        from its start ("SMITH" finds "SMITH^JOHN") unless it has a wildcard.
        """
        params: dict[str, str] = {}
        if self.patient and patient_key == "PatientName":
            has_wildcard = "*" in self.patient or "?" in self.patient
            params["PatientName"] = self.patient if has_wildcard else self.patient + "*"
        elif self.patient and patient_key == "PatientID":
            params["PatientID"] = self.patient
        if self.accession:
            params["AccessionNumber"] = self.accession
        if self.modality:
            params["ModalitiesInStudy"] = self.modality
        if self.first_day or self.last_day:
            first, last = _dicom_date(self.first_day), _dicom_date(self.last_day)
            params["StudyDate"] = first if first == last else f"{first}-{last}"
        return params

    def patient_keys(self) -> tuple[str | None, ...]:
        """The patient keys to search on: name and ID, or none."""
        return ("PatientName", "PatientID") if self.patient else (None,)


@dataclass(frozen=True)
class Study:
    """One study a search found, as the results and the details show it."""

    uid: str
    patient: str = ""
    patient_id: str = ""
    birth_date: str = ""
    sex: str = ""
    date: str = ""              # YYYY-MM-DD, or as the server sent it
    time: str = ""              # HH:MM
    modalities: tuple[str, ...] = ()
    description: str = ""
    accession: str = ""
    referring: str = ""
    institution: str = ""
    study_id: str = ""
    series: int | None = None
    images: int | None = None

    @property
    def modality(self) -> str:
        return ", ".join(self.modalities)


def _values(element: dict | None) -> list:
    if not isinstance(element, dict):
        return []
    values = element.get("Value")
    return values if isinstance(values, list) else []


def _text(dataset: dict, tag: str) -> str:
    values = _values(dataset.get(tag))
    if not values:
        return ""
    value = values[0]
    if isinstance(value, dict):         # a person name: its alphabetic form
        return str(value.get("Alphabetic", ""))
    return str(value).strip()


def _number(dataset: dict, tag: str) -> int | None:
    text = _text(dataset, tag)
    try:
        return int(float(text)) if text else None
    except ValueError:
        return None


def _show_date(text: str) -> str:
    m = _DATE.fullmatch(text)
    return f"{m[1]}-{m[2]}-{m[3]}" if m else text


def _show_time(text: str) -> str:
    digits = text.replace(":", "")
    return f"{digits[:2]}:{digits[2:4]}" if len(digits) >= 4 and digits[:4].isdigit() else text


def study_from_json(dataset: dict) -> Study | None:
    """A :class:`Study` from one QIDO-RS result, or None without a study UID."""
    if not isinstance(dataset, dict):
        return None
    uid = _text(dataset, "0020000D")
    if not uid:
        return None
    return Study(
        uid=uid,
        patient=_text(dataset, "00100010"),
        patient_id=_text(dataset, "00100020"),
        birth_date=_show_date(_text(dataset, "00100030")),
        sex=_text(dataset, "00100040"),
        date=_show_date(_text(dataset, "00080020")),
        time=_show_time(_text(dataset, "00080030")),
        modalities=tuple(str(v) for v in _values(dataset.get("00080061")) if v),
        description=_text(dataset, "00081030"),
        accession=_text(dataset, "00080050"),
        referring=_text(dataset, "00080090"),
        institution=_text(dataset, "00080080"),
        study_id=_text(dataset, "00200010"),
        series=_number(dataset, "00201206"),
        images=_number(dataset, "00201208"),
    )


@dataclass(frozen=True)
class Series:
    """One series of a study, as QIDO-RS lists it."""

    uid: str
    number: int | None = None
    modality: str = ""
    description: str = ""
    images: int | None = None

    @property
    def label(self) -> str:
        """How the series is named on screen: its description, or its number."""
        if self.description:
            return self.description
        return f"Series {self.number}" if self.number is not None else "Series"

    @property
    def kind(self) -> str:
        return series_type(self.modality, self.description)


def series_from_json(dataset: dict) -> Series | None:
    """A :class:`Series` from one QIDO-RS result, or None without a series UID."""
    if not isinstance(dataset, dict):
        return None
    uid = _text(dataset, "0020000E")
    if not uid:
        return None
    return Series(uid=uid, number=_number(dataset, "00200011"),
                  modality=_text(dataset, "00080060"),
                  description=_text(dataset, "0008103E"),
                  images=_number(dataset, "00201209"))


#: Words in a series description that name its scan type, checked in order:
#: the first that matches names the group. Matched as whole words, any case.
SCAN_TYPES = (
    ("Localizer", ("scout", "localizer", "localiser", "locator", "survey",
                   "topogram", "3-plane", "3 plane", "tri-plane")),
    ("Diffusion", ("dwi", "diffusion", "adc", "dti", "trace")),
    ("Perfusion", ("perfusion", "pwi", "dsc", "asl")),
    ("T2", ("t2", "flair", "stir", "t2*", "swi", "haste")),
    ("T1", ("t1", "mprage", "spgr", "tfl", "vibe", "flash")),
    ("Angiography", ("angio", "tof", "mra", "cta")),
    ("Axial", ("axial", "ax", "tra", "transverse")),
    ("Coronal", ("coronal", "cor")),
    ("Sagittal", ("sagittal", "sag")),
)


def series_type(modality: str, description: str) -> str:
    """The scan type a series is grouped under on the PACS page.

    Read from the words of its description (:data:`SCAN_TYPES`); a series
    whose description names none is grouped by its modality, or as Other.
    """
    lowered = description.lower()
    words = set(re.findall(r"[a-z0-9*]+(?:-[a-z0-9]+)?", lowered))
    for kind, names in SCAN_TYPES:
        if any(name in words or (" " in name and name in lowered) for name in names):
            return kind
    return modality or "Other"
