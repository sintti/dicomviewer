"""What the Sector Analysis tab shows: one readout per layout found (D8, SRS-081).

Where values come from is kept apart from how they are drawn: a source reads
a layout's values from the dataset, and the figure draws whatever readout it
is given. The one source is Topcon Maestro's JSON sector payload in its
private data, for RNFL-12 and Macula-6 (SRS-082).

Pure: no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

from dicomviewer.core.values import is_na
from dicomviewer.sectors.detection import SectorData, detect_macula, detect_rnfl
from dicomviewer.sectors.layouts import MACULA_6, RNFL_12, Layout, eye_of
from dicomviewer.sectors.tags import SECTOR_SEQUENCE

RNFL, MACULA = "rnfl", "macula"

#: What a file with no sector data is told was looked for.
LOOKED_FOR = ("No sector data in this file. Sector Analysis shows the RNFL-12 and "
              "Macula-6 values Topcon Maestro stores as JSON in its private data.")


@dataclass(frozen=True)
class Readout:
    """One layout's values, with what the card says about them."""

    key: str
    layout: Layout
    values: list
    #: The value shown in an empty centre, when the layout has one.
    total: float | str | None
    #: What is measured, and its unit: "GCL+", "µm".
    quantity: str
    unit: str
    #: ``R``, ``L`` or "" when the file does not say.
    eye: str
    #: Values the source gives beside the sectors: (name, text).
    summary: tuple[tuple[str, str], ...]
    #: Where the values came from, as the card's footer says it.
    source: str
    #: The caption under the figure (SRS-030, SRS-031); "" for none.
    caption: str = ""
    #: The Topcon item behind the values, where an edit is written back.
    data: SectorData | None = None


def _with_unit(value, unit: str, decimals: int = 0) -> str:
    if value is None:
        return ""
    if is_na(value):
        return "n/a"
    return f"{value:.{decimals}f} {unit}"


def file_eye(ds) -> str:
    """The eye the file is of: Image Laterality, then Laterality (SRS-040)."""
    for keyword in ("ImageLaterality", "Laterality"):
        try:
            eye = eye_of(ds.get(keyword))
        except Exception:               # noqa: BLE001 - SRS-013: unreadable
            eye = ""
        if eye:
            return eye
    return ""


def _topcon(key: str, layout: Layout, data: SectorData, eye: str) -> Readout:
    layer = data.description.split("  ·  ")[0]
    summary = (("Total", _with_unit(data.total, "µm")),) if data.total is not None else ()
    group, element = SECTOR_SEQUENCE
    return Readout(key, layout, list(data.values), data.total, layer, "µm", eye, summary,
                   f"Topcon private · ({group:04X},{element:04X}) item {data.item_index}",
                   data.description, data)


def topcon_readout(key: str, data: SectorData | None, eye: str) -> Readout | None:
    if data is None:
        return None
    return _topcon(key, RNFL_12 if key == RNFL else MACULA_6, data, eye)


def find_readouts(ds) -> list[Readout]:
    """Every layout *ds* carries Topcon sector data for: RNFL-12, then Macula-6."""
    eye = file_eye(ds)
    found = [topcon_readout(RNFL, detect_rnfl(ds), eye),
             topcon_readout(MACULA, detect_macula(ds), eye)]
    return [readout for readout in found if readout is not None]
