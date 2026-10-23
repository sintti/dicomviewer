"""SRS-081 — sector layouts (design D8).

TC-SLAY-01 .. TC-SLAY-07. Unit cases drive the layout definitions
(:mod:`dicomviewer.sectors.layouts`); widget cases load datasets into a
``SectorPanel`` and read its cards. The design is
``aidocs/design/improvements/D8-sector-layouts.md``.
"""

from __future__ import annotations

import json
import math

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QScrollArea

from dicomviewer.sectors import layouts as layouts_mod
from dicomviewer.sectors.layouts import (
    MACULA_6, RNFL_12, load_layouts, nasal_on_right, sector_at,
)
from dicomviewer.sectors.panel import NO_EYE, TWO_COLUMNS, SectorPanel
from dicomviewer.sectors.readouts import LOOKED_FOR
from dicomviewer.sectors.widgets import Macula6Widget, RNFL12Widget, SectorFigure
from factory import RNFL_KEYS, ds_min, ds_topcon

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
    assert set(load_layouts()) == {"rnfl-12", "macula-6"}
    assert list(RNFL_12.labels) == [k[3:] for k in RNFL_KEYS]
    assert list(MACULA_6.labels) == ["S", "NS", "NI", "I", "TI", "TS"]
    assert RNFL_12.sectors == (12,) and MACULA_6.sectors == (0, 6)
    for cls, layout in ((RNFL12Widget, RNFL_12), (Macula6Widget, MACULA_6)):
        assert issubclass(cls, SectorFigure) and cls().layout_def is layout
    # RNFL sectors are centred on the hours; Macula's boundaries are at 30°.
    assert [RNFL_12.centre_deg(i) for i in range(12)] == [i * 30.0 for i in range(12)]
    assert MACULA_6.span(0) == (330.0, 60.0)


# ── TC-SLAY-02 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_02_mirrored_geometry_and_the_one_switch(monkeypatch):
    """AC-5: mirrored, nasal is at 9 o'clock; a fundus figure puts nasal
    toward the disc for the eye, on the right with no eye; one switch turns
    mirroring off."""
    assert sector_at(RNFL_12, *_point(90, 0.7), 100) == 3            # N at 3 o'clock
    assert sector_at(RNFL_12, *_point(270, 0.7), 100, mirrored=True) == 3
    assert sector_at(MACULA_6, *_point(60, 0.6), 100) == 1           # NS
    assert sector_at(MACULA_6, *_point(300, 0.6), 100, mirrored=True) == 1
    assert sector_at(MACULA_6, *_point(0, 0.1), 100) is None         # the fovea
    assert sector_at(RNFL_12, *_point(0, 1.1), 100) is None
    assert nasal_on_right(RNFL_12, "R") and not nasal_on_right(RNFL_12, "L")
    assert nasal_on_right(RNFL_12, "")
    monkeypatch.setattr(layouts_mod, "MIRROR_LEFT_EYE", False)
    assert nasal_on_right(RNFL_12, "L") and nasal_on_right(MACULA_6, "L")


# ── TC-SLAY-03 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_03_a_topcon_card(qtbot):
    """AC-3, AC-4: layout, quantity, unit, eye and source; every value in
    the figure is in the table with its full name, then the Total."""
    p = _panel(qtbot)
    assert p.load_dataset(ds_topcon("macula")) is True
    (card,) = p.cards
    assert card.title.text() == "Macula-6"
    assert card.quantity.text() == "Macula6 · µm"
    assert card.footer.text() == "Topcon private · (3F93,101F) item 2"
    rows = _rows(card)
    assert [name for name, _ in rows[:6]] == list(MACULA_6.names)
    assert rows[0] == ("Superior", "250.0 µm")
    assert rows[6:] == [("Total", "280 µm")]


# ── TC-SLAY-04 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_04_the_eye_of_a_card(qtbot):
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


# ── TC-SLAY-05 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_05_a_mirrored_figure_is_clicked_where_it_is_drawn(qtbot, qid):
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


# ── TC-SLAY-06 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_06_edit_from_the_table(qtbot, qid):
    """AC-6: a value is edited by double-clicking its table cell."""
    qid("66", True)
    p = _panel(qtbot)
    p.load_dataset(ds_topcon("macula"))
    card = p._macula_card
    card.table.itemDoubleClicked.emit(card.table.item(2, 1))
    assert p._macula_widget.value(2) == 66.0
    assert _rows(card)[2] == ("Nasal inferior", "66.0 µm")


# ── TC-SLAY-07 ───────────────────────────────────────────────────────────────

def test_TC_SLAY_07_cards_flow_into_columns_and_say_when_there_are_none(qtbot):
    """AC-7, and D8's flow: two columns when the slot is wide, one when
    narrow, with the table under the figure and the short eye badge."""
    p = _panel(qtbot)
    assert p.load_dataset(ds_min()) is False
    assert p.cards == [] and p.empty.isVisible() and p.empty.text() == LOOKED_FOR

    p.area.resize(TWO_COLUMNS + 100, 900)
    ds = ds_topcon("both")
    ds.ImageLaterality = "R"
    p.load_dataset(ds)
    assert not p.empty.isVisible()
    qtbot.waitUntil(lambda: p._columns == 2)
    first, second = p.cards
    qtbot.waitUntil(lambda: first.x() < second.x())
    assert first.y() == second.y()
    p.area.resize(340, 900)
    qtbot.waitUntil(lambda: p._columns == 1)
    qtbot.waitUntil(lambda: first.y() < second.y() and first.eye.text() == "OD")
    qtbot.waitUntil(lambda: first.table.y() > first.figure_area.y())
