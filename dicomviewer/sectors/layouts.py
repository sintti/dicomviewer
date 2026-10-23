"""Sector layouts: what a figure looks like, as data (D8, SRS-081).

Each figure -- RNFL-12, Macula-6, the ETDRS grid -- is drawn from a
definition in ``dicomviewer/data/sectors/layouts.json``, not from a widget
class of its own. A definition is drawn for a right eye; whether a left eye's
figure is mirrored is decided once, by :func:`nasal_on_right`.

Pure: no Qt. The geometry here (which sector a point falls in, where each
sector lies) is what the figure paints and hit-tests with.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

LAYOUTS_FILE = (Path(__file__).resolve().parent.parent / "data" / "sectors"
                / "layouts.json")

#: Whether a ``fundus`` figure is mirrored for the left eye, so that nasal
#: lies toward the optic disc as in a fundus image: on the right for OD, on
#: the left for OS. The recommended answer to D8's open question; the one
#: place the choice is made, so it can be turned the other way.
MIRROR_LEFT_EYE = True

#: The innermost of several rings is never drawn smaller than this, in px.
MIN_INNER_PX = 6

RIGHT, LEFT = "R", "L"


@dataclass(frozen=True)
class Layout:
    """One figure's definition; values are in ring order, inner first."""

    id: str
    title: str
    #: Each ring's outer radius, as a share of the figure's radius.
    rings: tuple[float, ...]
    #: Each ring's diameter on the retina, in mm, when the layout fixes it.
    rings_mm: tuple[float, ...]
    #: How many sectors each ring has: 0 an empty ring, 1 a whole disc.
    sectors: tuple[int, ...]
    #: Where a divided ring's first sector begins, clockwise from 12 o'clock.
    start_deg: float
    #: ``fundus`` (mirrored by eye, per :func:`nasal_on_right`) or ``fixed``.
    orient: str
    labels: tuple[str, ...]
    names: tuple[str, ...]
    decimals: int = 0
    #: Where a sector's label and value sit, as a share of the radius; with
    #: no label_frac the label is not drawn and the value sits mid-ring.
    label_frac: float | None = None
    value_frac: float | None = None
    #: Font sizes as the radius divided by these.
    label_px: int = 10
    value_px: int = 8
    #: What the empty centre shows: ``total``, or nothing.
    centre: str = ""

    @property
    def count(self) -> int:
        """How many values the layout holds."""
        return sum(self.sectors)

    def ring_of(self, index: int) -> int:
        """The ring value *index* lies in."""
        for ring, n in enumerate(self.sectors):
            if index < n:
                return ring
            index -= n
        raise IndexError(index)

    def first_of(self, ring: int) -> int:
        """The index of *ring*'s first value."""
        return sum(self.sectors[:ring])

    def span(self, index: int) -> tuple[float, float]:
        """(start, extent) of sector *index*, in degrees clockwise from 12
        o'clock, drawn for a right eye; a whole disc is (0, 360)."""
        ring = self.ring_of(index)
        n = self.sectors[ring]
        if n == 1:
            return 0.0, 360.0
        width = 360.0 / n
        return (self.start_deg + (index - self.first_of(ring)) * width) % 360, width

    def centre_deg(self, index: int) -> float:
        start, width = self.span(index)
        return (start + width / 2) % 360

    def format(self, value) -> str:
        """*value* as the figure and the table show it."""
        if value is None:
            return ""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f"{value:.{self.decimals}f}"
        return str(value)

    @property
    def size_text(self) -> str:
        """``1, 3 and 6 mm circles``, or nothing when the layout fixes none."""
        if not self.rings_mm:
            return ""
        sizes = [f"{mm:g}" for mm in self.rings_mm]
        joined = sizes[0] if len(sizes) == 1 else ", ".join(sizes[:-1]) + " and " + sizes[-1]
        return f"{joined} mm circles"


def _layout(entry: dict) -> Layout:
    return Layout(
        id=entry["id"], title=entry["title"], rings=tuple(entry["rings"]),
        rings_mm=tuple(entry.get("rings_mm") or ()), sectors=tuple(entry["sectors"]),
        start_deg=float(entry.get("start_deg", 0)), orient=entry.get("orient", "fixed"),
        labels=tuple(entry["labels"]), names=tuple(entry["names"]),
        decimals=int(entry.get("decimals", 0)), label_frac=entry.get("label_frac"),
        value_frac=entry.get("value_frac"), label_px=int(entry.get("label_px", 10)),
        value_px=int(entry.get("value_px", 8)), centre=entry.get("centre", ""))


def load_layouts(path: Path = LAYOUTS_FILE) -> dict[str, Layout]:
    """Every layout the app ships, by id."""
    entries = json.loads(path.read_text(encoding="utf-8"))["layouts"]
    return {entry["id"]: _layout(entry) for entry in entries}


LAYOUTS = load_layouts()
RNFL_12, MACULA_6, ETDRS_9 = LAYOUTS["rnfl-12"], LAYOUTS["macula-6"], LAYOUTS["etdrs-9"]


# ── Orientation ──────────────────────────────────────────────────────────────

def eye_of(laterality) -> str:
    """``R``, ``L`` or "" from a laterality value as stored."""
    text = str(laterality or "").strip().upper()
    return text if text in (RIGHT, LEFT) else ""


def nasal_on_right(layout: Layout, eye: str) -> bool:
    """Whether *layout*'s figure for *eye* puts nasal on the right.

    The one place the orientation is decided (D8): a ``fundus`` figure puts
    nasal toward the optic disc, on the left for a left eye, while
    :data:`MIRROR_LEFT_EYE` holds; a ``fixed`` one, and a figure for an eye
    not recorded, keep nasal on the right.
    """
    if layout.orient != "fundus" or not MIRROR_LEFT_EYE:
        return True
    return eye != LEFT


def shown_deg(clock: float, mirrored: bool) -> float:
    """A clockwise angle as drawn: reflected about 12 o'clock when mirrored."""
    return (-clock) % 360 if mirrored else clock % 360


# ── Geometry ─────────────────────────────────────────────────────────────────

def ring_radii(layout: Layout, r: float) -> list[float]:
    """Each ring's outer radius in px, for a figure of radius *r*."""
    radii = [layout.rings[i] * r for i in range(len(layout.rings))]
    if len(radii) > 1:
        radii[0] = max(MIN_INNER_PX, int(radii[0]))
    return radii


def sector_at(layout: Layout, dx: float, dy: float, r: float,
              mirrored: bool = False) -> int | None:
    """The value index at (*dx*, *dy*) from the centre (y down), or None
    outside the figure or in an empty ring."""
    d = math.hypot(dx, dy)
    if d > r:
        return None
    radii = ring_radii(layout, r)
    ring = next((i for i, outer in enumerate(radii) if d <= outer), len(radii) - 1)
    n = layout.sectors[ring]
    if n == 0:
        return None
    first = layout.first_of(ring)
    if n == 1:
        return first
    clock = shown_deg(90 - math.degrees(math.atan2(-dy, dx)), mirrored)
    offset = (clock - layout.start_deg) % 360
    return first + int(offset // (360.0 / n)) % n
