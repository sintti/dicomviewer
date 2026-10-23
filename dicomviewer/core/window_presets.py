"""Window presets (D4, SRS-077): named windows to show a greyscale image with.

The list a slot offers is, in order: the file's own windows and VOI LUTs,
the built-in group for the file's modality (CT for now), the user's own
presets for that modality or for all, and the full pixel range. The image
panel adds the full range, which it works out from the frame; everything
else is here. The user's presets are kept in the settings as JSON.

Nothing here touches Qt.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

#: Where a preset comes from, in list order.
FILE, LUT, MODALITY, USER, FULL = "file", "lut", "modality", "user", "full"
#: A user preset for every modality.
ALL_MODALITIES = ""
#: The longest name kept.
NAME_LIMIT = 40
#: What the full pixel range is called.
FULL_RANGE_NAME = "Full pixel range"


@dataclass(frozen=True)
class WindowPreset:
    """A window by name: its centre and width, in the units the image is
    shown in, and where it comes from.

    A VOI LUT from the file carries the LUT as *voi*, and the window that
    shows its whole output. *modality* is the modality a built-in or user
    preset belongs to, or ALL_MODALITIES. *index* tells apart the file's
    windows that share a name and values.
    """

    name: str
    wc: float
    ww: float
    source: str = USER
    modality: str = ALL_MODALITIES
    index: int = 0
    voi: object = field(default=None, compare=False, repr=False)

    @property
    def values(self) -> str:
        """Its width and level, as the readout says them: "W 1500  L -600"."""
        if self.source == LUT:
            return "VOI LUT"
        return f"W {number(self.ww)}  L {number(self.wc)}"

    def fits(self, modality: str) -> bool:
        """Whether it is offered for an image of *modality*."""
        return self.modality == ALL_MODALITIES or self.modality == modality


def number(value: float) -> str:
    """*value* as the window readout writes it: whole, else to two places."""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


#: The built-in groups, by modality: centre and width.
BUILT_IN = {
    "CT": (
        ("Soft tissue", 40, 400),
        ("Lung", -600, 1500),
        ("Bone", 400, 1800),
        ("Brain", 40, 80),
        ("Mediastinum", 50, 350),
    ),
}


def modality_presets(modality: str) -> tuple[WindowPreset, ...]:
    """The built-in presets for *modality*; none for most."""
    return tuple(WindowPreset(name, wc, ww, MODALITY, modality)
                 for name, wc, ww in BUILT_IN.get(modality, ()))


CT_PRESETS = modality_presets("CT")


def preset_list(file_presets, modality: str, user_presets, built_in: bool = True,
                full: WindowPreset | None = None) -> list[WindowPreset]:
    """What a slot showing an image of *modality* offers, in the design's
    order; *full*, the full pixel range, last when given."""
    presets = list(file_presets)
    if built_in:
        presets += modality_presets(modality)
    presets += [p for p in user_presets if p.fits(modality)]
    if full is not None:
        presets.append(full)
    return presets


# ── The user's presets, as kept in the settings ──────────────────────────────

def _finite(value) -> float:
    number_ = float(value)
    if not math.isfinite(number_):
        raise ValueError(value)
    return number_


def user_presets_from_json(text: str) -> list[WindowPreset]:
    """The user presets *text* holds; an entry that is not one is left out,
    as is a second of the same name and modality."""
    try:
        entries = json.loads(text) if text else []
    except (TypeError, ValueError):
        return []
    presets, seen = [], set()
    for entry in entries if isinstance(entries, list) else []:
        try:
            name = str(entry["name"]).strip()[:NAME_LIMIT]
            modality = str(entry.get("modality", "") or "").strip().upper()
            wc, ww = _finite(entry["wc"]), _finite(entry["ww"])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if name and ww >= 1 and (name, modality) not in seen:
            seen.add((name, modality))
            presets.append(WindowPreset(name, wc, ww, USER, modality))
    return presets


def user_presets_to_json(presets) -> str:
    return json.dumps([{"name": p.name, "modality": p.modality, "wc": p.wc, "ww": p.ww}
                       for p in presets])


def with_preset(presets, preset: WindowPreset) -> tuple[list[WindowPreset], bool]:
    """*presets* with *preset* added at the end, or in place of the one of the
    same name and modality; and whether one was replaced."""
    same = [i for i, p in enumerate(presets)
            if p.name == preset.name and p.modality == preset.modality]
    presets = list(presets)
    if same:
        presets[same[0]] = preset
        return presets, True
    return presets + [preset], False
