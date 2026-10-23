"""SRS-081 — sector layouts, ETDRS first (design D8).

TC-SLAY-01 .. TC-SLAY-10. Unit cases drive the layout definitions
(:mod:`dicomviewer.sectors.layouts`) and the report reader
(:mod:`dicomviewer.sectors.etdrs`); widget cases load datasets into a
``SectorPanel`` and read its cards. The design is
``aidocs/design/improvements/D8-sector-layouts.md``.
"""

from __future__ import annotations

import json
import math

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QInputDialog, QScrollArea

from dicomviewer.core.values import NA_VALUE
from dicomviewer.sectors import layouts as layouts_mod
from dicomviewer.sectors.etdrs import detect_etdrs
from dicomviewer.sectors.layouts import (
    ETDRS_9, MACULA_6, RNFL_12, load_layouts, nasal_on_right, sector_at,
)
from dicomviewer.sectors.panel import NO_EYE, TWO_COLUMNS, SectorPanel
from dicomviewer.sectors.readouts import LOOKED_FOR, READ_ONLY, find_readouts
from dicomviewer.sectors.widgets import Macula6Widget, RNFL12Widget, SectorFigure
from factory import (
    ETDRS_VALUES, RNFL_KEYS, ds_etdrs_report, ds_min, ds_topcon, etdrs_measurement,
)

pytestmark = pytest.mark.usefixtures("qapp")


def _panel(qtbot, width=600):
    """A panel in a scroll area, as the slot holds it."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    p = SectorPanel()
    area.setWidget(p)
    qtbot.addWidget(area)
    area.resize(width, 900)
    area.show()
    qtbot.waitExposed(area)
    p.area = area
    return p


def _point(clock, frac, r=100):
    """(dx, dy) at *clock* degrees clockwise from 12 and *frac* of *r*."""
    a = math.radians(90 - clock)
    return frac * r * math.cos(a), -frac * r * math.sin(a)


def _rows(card):
    return [(card.table.item(r, 0).text(), card.table.item(r, 1).text())
            for r in range(card.table.rowCount())]


def _click(figure, clock, frac=0.7):
    cx, cy, r, _ = figure._geometry()
    a = math.radians(90 - clock)
    pos = QPointF(cx + frac * r * math.cos(a), cy - frac * r * math.sin(a))
    figure.mousePressEvent(QMouseEvent(
        QEvent.Type.MouseButtonPress, pos, pos, Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))


# ── TC-SLAY-01 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_01_the_topcon_wheels_are_layout_definitions():
    """AC-1: RNFL-12 and Macula-6 come from the shipped definitions, with
    today's labels and order; the wheels are the one figure drawing them."""
    shipped = load_layouts()
    assert set(shipped) == {"rnfl-12", "macula-6", "etdrs-9"}
    assert list(RNFL_12.labels) == [k[3:] for k in RNFL_KEYS]
    assert list(MACULA_6.labels) == ["S", "NS", "NI", "I", "TI", "TS"]
    assert RNFL_12.sectors == (12,) and MACULA_6.sectors == (0, 6)
    assert ETDRS_9.sectors == (1, 4, 4) and ETDRS_9.rings_mm == (1, 3, 6)
    assert ETDRS_9.size_text == "1, 3 and 6 mm circles"
    for cls, layout in ((RNFL12Widget, RNFL_12), (Macula6Widget, MACULA_6)):
        assert issubclass(cls, SectorFigure) and cls().layout_def is layout
    # RNFL sectors are centred on the hours; Macula's boundaries are at 30°.
    assert [RNFL_12.centre_deg(i) for i in range(12)] == [i * 30.0 for i in range(12)]
    assert MACULA_6.span(0) == (330.0, 60.0)


# ── TC-SLAY-02 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_02_etdrs_geometry():
    """AC-2, AC-5: the centre disc, then superior, nasal, inferior and temporal
    in each ring, divided at 45° ... 315°; mirrored, nasal is on the left."""
    expect = {(0, 0.1): 0, (0, 0.3): 1, (90, 0.3): 2, (180, 0.3): 3, (270, 0.3): 4,
              (0, 0.8): 5, (90, 0.8): 6, (180, 0.8): 7, (270, 0.8): 8,
              (44, 0.8): 5, (46, 0.8): 6}
    for (clock, frac), index in expect.items():
        assert sector_at(ETDRS_9, *_point(clock, frac), 100) == index, (clock, frac)
    assert sector_at(ETDRS_9, *_point(0, 1.1), 100) is None
    # Mirrored: 3 o'clock is temporal, 9 o'clock nasal.
    assert sector_at(ETDRS_9, *_point(90, 0.8), 100, mirrored=True) == 8
    assert sector_at(ETDRS_9, *_point(270, 0.8), 100, mirrored=True) == 6
    # RNFL's nasal sector (index 3) sits at 9 o'clock when mirrored.
    assert sector_at(RNFL_12, *_point(270, 0.7), 100, mirrored=True) == 3


# ── TC-SLAY-03 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_03_orientation_is_decided_in_one_place(monkeypatch):
    """AC-5: a fundus figure puts nasal toward the disc for the eye; with no
    eye, nasal is on the right; one switch turns mirroring off."""
    assert nasal_on_right(ETDRS_9, "R") and not nasal_on_right(ETDRS_9, "L")
    assert nasal_on_right(ETDRS_9, "")
    monkeypatch.setattr(layouts_mod, "MIRROR_LEFT_EYE", False)
    assert nasal_on_right(ETDRS_9, "L") and nasal_on_right(RNFL_12, "L")


# ── TC-SLAY-04 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_04_a_macular_grid_report_is_read():
    """AC-2: each eye's nine subfields, centre point and volume, right eye
    first; the retired SRT laterality codes too; a missing value is n/a."""
    values = list(ETDRS_VALUES)
    values[4] = None
    ds = ds_etdrs_report(etdrs_measurement("L", laterality_scheme="SRT"),
                         etdrs_measurement("R", values=values, volume=None))
    right, left = detect_etdrs(ds)
    assert right.eye == "R" and left.eye == "L"
    assert right.values[:4] == ETDRS_VALUES[:4] and right.values[4] == NA_VALUE
    assert right.total_volume is None and left.total_volume == pytest.approx(8.61)
    assert left.centre_point == pytest.approx(258.0)
    assert detect_etdrs(ds_min()) == [] and detect_etdrs(ds_topcon("both")) == []


# ── TC-SLAY-05 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_05_an_etdrs_card(qtbot):
    """AC-2, AC-3, AC-4: layout, quantity, unit, eye and source; every value in
    the figure is in the table with its full name, then the summary."""
    p = _panel(qtbot)
    assert p.load_dataset(ds_etdrs_report()) is True
    (card,) = p.cards
    assert card.title.text() == "ETDRS grid"
    assert card.quantity.text() == "Retinal thickness · µm"
    qtbot.waitUntil(lambda: card.eye.text() == "OD · right eye")
    assert card.footer.text() == ("1, 3 and 6 mm circles · from Macular Grid Thickness "
                                  "and Volume Report")
    rows = _rows(card)
    assert rows[0] == ("Centre (CST)", "262 µm")
    assert [name for name, _ in rows[:9]] == list(ETDRS_9.names)
    assert rows[9:] == [("Centre point thickness", "258 µm"), ("Total volume", "8.61 mm³")]
    assert card.figure.values() == ETDRS_VALUES


# ── TC-SLAY-06 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_06_the_eye_of_a_topcon_card(qtbot):
    """AC-3, AC-5: Image Laterality, then Laterality; a left eye's figure is
    mirrored and says so; with no eye, nasal stays on the right."""
    p = _panel(qtbot)
    ds = ds_topcon("both")
    ds.Laterality = "L"
    p.load_dataset(ds)
    assert [c.title.text() for c in p.cards] == ["RNFL-12", "Macula-6"]
    card = p._rnfl_card
    qtbot.waitUntil(lambda: card.eye.text() == "OS · left eye")
    assert p._rnfl_widget.mirrored
    assert p._rnfl_widget.accessibleName() == "RNFL-12, left eye, nasal on the left"
    assert card.quantity.text() == "RNFL · µm"
    assert card.footer.text() == "Topcon private · (3F93,101F) item 0"
    ds.ImageLaterality = "R"                        # the more specific of the two
    p.load_dataset(ds)
    assert card.eye.text() == "OD · right eye" and not p._rnfl_widget.mirrored

    p.load_dataset(ds_topcon("both"))
    assert card.eye.text() == NO_EYE and not p._macula_widget.mirrored
    assert p._macula_widget.accessibleName().endswith("nasal on the right")


# ── TC-SLAY-07 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_07_a_mirrored_figure_is_clicked_where_it_is_drawn(qtbot, qid):
    """AC-5, AC-6: on a left eye's RNFL figure, 9 o'clock is the nasal sector,
    and editing it writes the nasal value."""
    qid("77", True)
    p = _panel(qtbot)
    ds = ds_topcon("rnfl")
    ds.ImageLaterality = "L"
    p.load_dataset(ds)
    got = []
    p._rnfl_widget.sector_clicked.connect(got.append)
    _click(p._rnfl_widget, 270)
    assert got == [3] and p._rnfl_widget.value(3) == 77.0
    payload = p._dataset[0x3F93, 0x101F].value[p._rnfl.item_index][0x3F93, 0x1023].value
    assert json.loads(payload)["12_N"] == 77.0


# ── TC-SLAY-08 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_08_edit_from_the_table_and_report_values_are_read_only(
        qtbot, qid, monkeypatch):
    """AC-6: a Topcon value is edited by double-clicking its table cell; an
    ETDRS value from a report cannot be, and says why."""
    qid("66", True)
    p = _panel(qtbot)
    p.load_dataset(ds_topcon("macula"))
    card = p._macula_card
    card.table.itemDoubleClicked.emit(card.table.item(2, 1))
    assert p._macula_widget.value(2) == 66.0
    assert _rows(card)[2] == ("Nasal inferior", "66.0 µm")

    asked = []
    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda *a, **k: asked.append(a) or ("1", True)))
    p.load_dataset(ds_etdrs_report())
    (report,) = p.cards
    report.table.itemDoubleClicked.emit(report.table.item(0, 1))
    _click(report.figure, 0, 0.05)
    assert asked == []
    assert report.figure.toolTip() == READ_ONLY
    assert report.table.item(0, 1).toolTip() == READ_ONLY
    assert not find_readouts(ds_etdrs_report())[0].writable


# ── TC-SLAY-09 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_09_no_sector_data_says_what_was_looked_for(qtbot):
    """AC-7."""
    p = _panel(qtbot)
    assert p.load_dataset(ds_min()) is False
    assert p.cards == [] and p.empty.isVisible() and p.empty.text() == LOOKED_FOR
    assert "RNFL-12" in LOOKED_FOR and "ETDRS" in LOOKED_FOR
    p.load_dataset(ds_etdrs_report())
    assert not p.empty.isVisible()
    p.clear()
    assert not p.empty.isVisible()


# ── TC-SLAY-10 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_10_cards_flow_into_columns(qtbot):
    """D8: two columns when the slot is wide, one when narrow; a narrow card
    has its table under the figure and the short eye badge."""
    p = _panel(qtbot, width=TWO_COLUMNS + 100)
    p.load_dataset(ds_etdrs_report(etdrs_measurement("R"), etdrs_measurement("L")))
    qtbot.waitUntil(lambda: p._columns == 2)
    first, second = p.cards
    qtbot.waitUntil(lambda: first.x() < second.x())
    assert first.y() == second.y()
    p.area.resize(340, 900)
    qtbot.waitUntil(lambda: p._columns == 1)
    qtbot.waitUntil(lambda: first.y() < second.y() and first.eye.text() == "OD")
    qtbot.waitUntil(lambda: first.table.y() > first.figure_area.y())
