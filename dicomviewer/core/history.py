"""The steps of a file's edit history (D7, SRS-080).

Each edit is one :class:`Change`: where the element is, its value before and
after, the view it came from, and when. A change finds its element again by
its path, so it can be undone and redone however the dataset around it has
been rebuilt by the steps between; the values are kept as copies, never as
the objects the dataset holds.

Pure pydicom: no Qt. The window keeps the changes on a ``QUndoStack``.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime

from pydicom.tag import Tag

from dicomviewer.core.values import format_value, set_element_value, tag_str

#: Where an edit was made, as the Changes tab's "Made in" says it.
TAGS, SECTOR_WHEEL, SEQUENCE_EDITOR = "Tags", "Sector wheel", "Sequence editor"

#: A path as the validation and the tags panel give one:
#: ``((sequence tag, item index), ..., tag)``.
Path = tuple


@dataclass(frozen=True)
class Change:
    """One step: an element's value before and after an edit."""

    path: Path
    name: str
    before: object
    after: object
    origin: str = TAGS
    time: datetime = field(default_factory=datetime.now)
    #: The text the Changes tab shows for each value, and for the element.
    before_text: str = ""
    after_text: str = ""
    location: str = ""
    #: The step's name, as Undo and Redo say it: "Slice Thickness".
    label: str = ""

    @property
    def tag(self) -> int:
        return self.path[-1]


def location_of(path: Path) -> str:
    """``(0040,0555)[1] › (0040,A043)``."""
    parts = [f"{tag_str(Tag(seq))}[{index}]" for seq, index in path[:-1]]
    return " › ".join(parts + [tag_str(Tag(path[-1]))])


def snapshot(element):
    """A copy of *element*'s value, as stored, that later edits cannot reach."""
    return copy.deepcopy(element._value if hasattr(element, "_value") else element.value)


def path_of(dataset, element, prefix: Path = ()) -> Path | None:
    """The path of *element* (the object itself) in *dataset*, or None."""
    for tag in list(dataset.keys()):
        try:
            found = dataset[tag]
        except Exception:           # noqa: BLE001 - SRS-013: an unreadable element
            continue
        if found is element:
            return prefix + (int(tag),)
        if getattr(found, "VR", None) == "SQ":
            try:
                items = list(found.value or ())
            except Exception:       # noqa: BLE001
                continue
            for index, item in enumerate(items):
                inner = path_of(item, element, prefix + ((int(tag), index),))
                if inner is not None:
                    return inner
    return None


def element_at(dataset, path: Path):
    """The element at *path* in *dataset*, or None if it is not there."""
    current = dataset
    try:
        for seq, index in path[:-1]:
            current = current[seq].value[index]
        return current[path[-1]]
    except Exception:               # noqa: BLE001 - not there any more
        return None


def change_for(dataset, element, before, origin: str = TAGS, **text) -> Change | None:
    """The change an edit just made to *element*, whose value was *before*;
    None if the element is not in *dataset*, or the value did not change."""
    path = path_of(dataset, element)
    after = snapshot(element)
    if path is None or _same(before, after):
        return None
    name = element.name if getattr(element, "keyword", "") else (
        getattr(element, "name", "") or location_of(path))
    shown = {"before_text": _text(element, before), "after_text": format_value(element),
             "location": location_of(path), "label": name}
    shown.update({k: v for k, v in text.items() if v})
    return Change(path, name, before, after, origin, **shown)


def unchanged(element, before) -> bool:
    """Whether an edit left *element*'s value as it was, *before*."""
    return _same(before, snapshot(element))


def apply(dataset, change: Change, undo: bool):
    """Put *change*'s value before (*undo*) or after back in *dataset*;
    return the element, or None if it is not there."""
    element = element_at(dataset, change.path)
    if element is None:
        return None
    value = copy.deepcopy(change.before if undo else change.after)
    if element.VR == "SQ":
        element.value = value
    else:
        try:
            set_element_value(element, value)
        except Exception:           # noqa: BLE001 - a value as stored: put back as is
            element._value = value
    return element


def edited_paths(dataset, changes, saved_index: int, index: int) -> set:
    """The paths whose element differs from the saved state: those *changes*
    between the saved marker and the current point touch, unless their value
    is back to what it was saved as. With no saved marker, every path."""
    if saved_index < 0:
        return {c.path for c in changes[:index]}
    low, high = sorted((saved_index, index))
    saved: dict = {}
    for change in changes[low:high]:
        if index > saved_index:
            # Done since the save: the first step's value before is the saved one.
            saved.setdefault(change.path, change.before)
        else:
            # Undone back past the save: the last step's value after is.
            saved[change.path] = change.after
    edited = set()
    for path, value in saved.items():
        element = element_at(dataset, path)
        if element is None or not _same(snapshot(element), value):
            edited.add(path)
    return edited


def _same(a, b) -> bool:
    try:
        return bool(a == b)
    except Exception:               # noqa: BLE001 - values that will not compare
        return False


def _text(element, value) -> str:
    """*value* as the tags panel shows *element* holding it."""
    current = element._value
    try:
        element._value = value
        return format_value(element)
    finally:
        element._value = current


def unsaved_text(name: str, steps: int) -> str:
    """"rnfl_od.dcm has 3 unsaved changes." """
    if steps <= 0:
        return f"{name} has unsaved changes."
    return f"{name} has {steps} unsaved change{'' if steps == 1 else 's'}."
