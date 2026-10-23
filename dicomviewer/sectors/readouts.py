"""What the Sector Analysis tab shows: one readout per layout found (D8, SRS-081).

Where values come from is kept apart from how they are drawn. A *source*
reads a layout's values from the dataset -- Topcon's private payload for
RNFL-12 and Macula-6, a Macular Grid Thickness and Volume Report for the
ETDRS grid -- and says whether they can be written back; the figure draws
whatever readout it is given.

Pure: no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

from dicomviewer.core.values import is_na
from dicomviewer.sectors.detection import SectorData, detect_macula, detect_rnfl
from dicomviewer.sectors.etdrs import detect_etdrs
from dicomviewer.sectors.layouts import ETDRS_9, MACULA_6, RNFL_12, Layout, eye_of
from dicomviewer.sectors.tags import SECTOR_SEQUENCE

RNFL, MACULA, ETDRS = "rnfl", "macula", "etdrs"

#: What a file with no sector data is told was looked for.
LOOKED_FOR = ("No sector data in this file. Looked for RNFL-12 and Macula-6 "
              "(Topcon private data) and the ETDRS grid (Macular Grid Thickness "
              "and Volume Report).")
#: Why an ETDRS value cannot be changed.
READ_ONLY = "Read-only: values come from a structured report"
REPORT_SOURCE = "from Macular Grid Thickness and Volume Report"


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
    #: The Topcon item behind the values, when they can be written back.
    data: SectorData | None = None

    @property
    def writable(self) -> bool:
        return self.data is not None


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
    """Every layout *ds* carries values for: RNFL-12, Macula-6, then each
    eye's ETDRS grid."""
    eye = file_eye(ds)
    found = [topcon_readout(RNFL, detect_rnfl(ds), eye),
             topcon_readout(MACULA, detect_macula(ds), eye)]
    for grid in detect_etdrs(ds):
        summary = tuple((name, text) for name, text in (
            ("Centre point thickness", _with_unit(grid.centre_point, "µm")),
            ("Total volume", _with_unit(grid.total_volume, "mm³", 2))) if text)
        found.append(Readout(f"{ETDRS}-{grid.eye or 'U'}", ETDRS_9, list(grid.values), None,
                             "Retinal thickness", "µm", grid.eye or eye, summary,
                             REPORT_SOURCE))
    return [readout for readout in found if readout is not None]
