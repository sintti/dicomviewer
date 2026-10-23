"""Layout presets: a slot layout and the scan type each slot shows, saved by
name and applied to another study (redesign step 23).

A preset says how many slots and, for each, which scan type it shows (as
:func:`~dicomviewer.pacs.query.series_type` names them: T2, Diffusion, CT…),
or that it is left empty. Applying it to a study puts in each slot the
study's first series of that type not already placed. Nothing here touches
Qt; the window keeps the presets in its settings as JSON.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

import pydicom

from dicomviewer.core.paths import natural_key
from dicomviewer.pacs.query import Series, series_type

#: Where the presets are kept, as a JSON list.
PRESETS_SETTING = "layout_presets"
#: The scan type of a slot the preset leaves empty.
EMPTY = ""
#: The longest name kept.
NAME_LIMIT = 60


@dataclass(frozen=True)
class LayoutPreset:
    """A named layout: how many slots, and the scan type of each."""

    name: str
    count: int
    kinds: tuple[str, ...]

    def describe(self) -> str:
        """The slots' scan types, as a menu shows them: "T2 · Diffusion · —"."""
        return " · ".join(kind or "—" for kind in self.kinds)


def presets_from_json(text: str, layouts=(1, 2, 3, 4)) -> list[LayoutPreset]:
    """The presets *text* holds; an entry that is not one is left out."""
    try:
        entries = json.loads(text) if text else []
    except (TypeError, ValueError):
        return []
    presets, names = [], set()
    for entry in entries if isinstance(entries, list) else []:
        try:
            name = str(entry["name"]).strip()[:NAME_LIMIT]
            count = int(entry["count"])
            kinds = tuple(str(k) for k in entry["kinds"])[:count]
        except (KeyError, TypeError, ValueError):
            continue
        if name and name not in names and count in layouts:
            names.add(name)
            presets.append(LayoutPreset(name, count, kinds + (EMPTY,) * (count - len(kinds))))
    return presets


def presets_to_json(presets: list[LayoutPreset]) -> str:
    return json.dumps([{"name": p.name, "count": p.count, "kinds": list(p.kinds)}
                       for p in presets])


def dataset_kind(ds) -> str:
    """The scan type of the file *ds*, as a preset records it."""
    def text(keyword):
        try:
            return str(ds.get(keyword, "") or "").strip()
        except Exception:       # a value lenient reading let through undecoded
            return ""
    return series_type(text("Modality"), text("SeriesDescription"))


def match(preset: LayoutPreset, series: list[Series]) -> list[Series | None]:
    """The series for each of the preset's slots: the first of its scan type,
    by series number, that no slot before it took; None for a slot left
    empty, or whose type the study has none of."""
    ordered = sorted(series, key=lambda s: (s.number is None, s.number or 0))
    taken: set[str] = set()
    placed: list[Series | None] = []
    for kind in preset.kinds:
        found = next((s for s in ordered if kind and s.kind == kind and s.uid not in taken),
                     None)
        if found is not None:
            taken.add(found.uid)
        placed.append(found)
    return placed


_TAGS = ["StudyInstanceUID", "SeriesInstanceUID", "SeriesNumber", "Modality",
         "SeriesDescription", "InstanceNumber"]


def study_series(paths: list[str], study_uid: str) -> tuple[list[Series], dict[str, str]]:
    """The series of study *study_uid* among the files *paths*, and the file
    each starts with (its lowest instance number). Reads headers only; a
    file that cannot be read, or is of another study, is passed over."""
    found: dict[str, dict] = {}
    for path in paths:
        try:
            ds = pydicom.dcmread(path, stop_before_pixels=True, specific_tags=_TAGS)
            if str(ds.get("StudyInstanceUID", "")) != study_uid:
                continue
            uid = str(ds.get("SeriesInstanceUID", "")) or "(no series UID)"
            number = ds.get("SeriesNumber")
            instance = ds.get("InstanceNumber")
            entry = found.setdefault(uid, {
                "number": int(number) if number not in (None, "") else None,
                "modality": str(ds.get("Modality", "") or ""),
                "description": str(ds.get("SeriesDescription", "") or ""),
                "files": []})
            key = (int(instance) if instance not in (None, "") else 1 << 30,
                   natural_key(os.path.basename(path)))
            entry["files"].append((key, path))
        except Exception:
            continue
    series, firsts = [], {}
    for uid, entry in found.items():
        series.append(Series(uid, entry["number"], entry["modality"].strip(),
                             entry["description"].strip(), len(entry["files"])))
        firsts[uid] = min(entry["files"])[1]
    return series, firsts
