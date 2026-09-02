"""TEST_CASES §3.7 — Sector wheels RNFL12Widget / Macula6Widget (Widget).

Headless QApplication. Hit-testing is driven by calling ``mousePressEvent`` with
synthesised ``QMouseEvent``s at polar coordinates computed from the widget's own
``_geometry()``. Text rendered by ``paintEvent`` is read back by spying on
``QPainter.drawText`` during a ``widget.grab()``.

The total/layer *caption* strings (TC-WHEEL-11 / TC-WHEEL-14) are composed by
``SectorPanel._try_auto_rnfl`` / ``_try_auto_macula``, not by the wheel widgets;
those two cases drive the static helpers directly — the assertion is the
AC-030-8 / AC-031-8 caption format either way.

TC-WHEEL-01 .. TC-WHEEL-16.
"""

from __future__ import annotations

import math

import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent, QPainter

from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.sectors.widgets import Macula6Widget, RNFL12Widget
from factory import (
    ds_topcon,
    macula_item,
    macula_payload,
    rnfl_item,
    rnfl_payload,
    topcon_seq,
)

pytestmark = pytest.mark.usefixtures("qapp")

LEFT = Qt.MouseButton.LeftButton
RIGHT = Qt.MouseButton.RightButton
MIDDLE = Qt.MouseButton.MiddleButton


# ── helpers ──────────────────────────────────────────────────────────────────

def _sized(cls, r=150, allow_tiny=False):
    w = cls()
    if allow_tiny:
        w.setMinimumSize(0, 0)
    w.resize(2 * r + 16, 2 * r + 36)
    cx, cy, gr, _ = w._geometry()
    assert gr == r, f"wanted r={r}, got {gr}"
    return w


def _spy(w):
    got = []
    w.sector_clicked.connect(got.append)
    return got


def _press(w, *, clock=None, frac=0.7, dist=None, button=LEFT):
    """Press at polar (clock° CW-from-top, radius = frac*r or dist px)."""
    cx, cy, r, _ = w._geometry()
    rad = dist if dist is not None else frac * r
    th = math.radians(90 - (clock or 0))
    x = cx + rad * math.cos(th)
    y = cy - rad * math.sin(th)
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(x, y), QPointF(x, y),
                     button, button, Qt.KeyboardModifier.NoModifier)
    w.mousePressEvent(ev)


def _drawn_texts(w, monkeypatch):
    texts = []
    real = QPainter.drawText

    def spy(self, *a, **k):
        strs = [x for x in a if isinstance(x, str)]
        if strs:
            texts.append(strs[-1])
        return real(self, *a, **k)

    monkeypatch.setattr(QPainter, "drawText", spy)
    w.grab()
    return texts


# ── TC-WHEEL-01 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cls,n", [(RNFL12Widget, 12), (Macula6Widget, 6)])
def test_TC_WHEEL_01_set_values_and_clear(cls, n):
    w = cls()
    w.set_values([1, 2, 3])
    assert len(w._values) == n
    assert w._values[:3] == [1, 2, 3] and all(v is None for v in w._values[3:])

    w.set_values(list(range(20)))
    assert len(w._values) == n and w._values == list(range(n))

    w.set_values([10, None, 30] + [None] * (n - 3))
    assert w._color(0) == cls.SECTOR_COLOR
    assert w._color(1) == cls.SECTOR_EMPTY_COLOR
    assert w._color(2) == cls.SECTOR_COLOR

    w.clear()
    assert w._values == [None] * n
    assert all(w._color(i) == cls.SECTOR_EMPTY_COLOR for i in range(n))


# ── TC-WHEEL-02 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_02_rnfl_sector_geometry_30deg_centred_on_hours():
    w = _sized(RNFL12Widget)
    got = _spy(w)
    span = {}
    for clock in range(360):
        got.clear()
        _press(w, clock=clock + 0.5, frac=0.7)
        span.setdefault(got[0], []).append(clock)

    assert set(span) == set(range(12))
    for i, clocks in span.items():
        assert len(clocks) == 30, f"sector {i} spans {len(clocks)}°"
    # Sector 0 straddles the 0/360 seam: centred on 12 o'clock, [345,360)∪[0,15).
    assert set(span[0]) == set(range(0, 15)) | set(range(345, 360))
    # Boundaries fall on the half-hour marks (k*30 + 15).
    for i in range(1, 12):
        assert min(span[i]) == i * 30 - 15
        assert max(span[i]) == i * 30 + 14


# ── TC-WHEEL-03 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_03_rnfl_hit_testing_all_12_sectors():
    w = _sized(RNFL12Widget)
    got = _spy(w)
    for i in range(12):
        got.clear()
        _press(w, clock=i * 30, frac=0.7)
        assert got == [i]


# ── TC-WHEEL-04 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_04_rnfl_wrap_around_seam():
    w = _sized(RNFL12Widget)
    got = _spy(w)
    for clock, expect in [(5, 0), (355, 0), (340, 11), (335, 11)]:
        got.clear()
        _press(w, clock=clock, frac=0.7)
        assert got == [expect], f"clock {clock}° -> {got}, expected {expect}"


# ── TC-WHEEL-05 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_05_rnfl_click_outside_radius_ignored():
    w = _sized(RNFL12Widget)
    got = _spy(w)
    _press(w, clock=45, frac=1.3)
    assert got == []


# ── TC-WHEEL-06 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_06_rnfl_non_left_button_ignored():
    w = _sized(RNFL12Widget)
    got = _spy(w)
    _press(w, clock=90, frac=0.7, button=RIGHT)
    _press(w, clock=90, frac=0.7, button=MIDDLE)
    assert got == []


# ── TC-WHEEL-07 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_07_macula_hit_testing_all_6_sectors():
    w = _sized(Macula6Widget)
    got = _spy(w)
    for i in range(6):
        got.clear()
        _press(w, clock=i * 60, frac=0.6)
        assert got == [i]


# ── TC-WHEEL-08 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_08_macula_click_inside_fovea_ignored():
    w = _sized(Macula6Widget)              # r=150 -> fovea ir = 30
    got = _spy(w)
    _press(w, clock=0, dist=0.0)           # dead centre
    _press(w, clock=40, dist=0.1 * 150)    # inside the 1/5-radius fovea
    assert got == []


# ── TC-WHEEL-09 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_09_macula_outside_radius_or_non_left_ignored():
    w = _sized(Macula6Widget)
    got = _spy(w)
    _press(w, clock=30, frac=1.2)
    _press(w, clock=30, frac=0.6, button=RIGHT)
    assert got == []


# ── TC-WHEEL-10 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_10_rnfl_value_display_thresholds(monkeypatch):
    vals = [70.4, 70.6, "n/a"] + [80.0] * 9
    w = _sized(RNFL12Widget, r=150)
    w.set_values(vals)
    t150 = _drawn_texts(w, monkeypatch)
    assert "70" in t150 and "71" in t150 and "n/a" in t150   # whole number / marker

    w2 = _sized(RNFL12Widget, r=20, allow_tiny=True)
    w2.set_values(vals)
    t20 = _drawn_texts(w2, monkeypatch)
    assert t20 == ["RNFL-12"]              # r < 30: labels/values not drawn

    w3 = _sized(RNFL12Widget, r=8, allow_tiny=True)
    w3.set_values(vals)
    t8 = _drawn_texts(w3, monkeypatch)
    assert t8 == ["RNFL-12"]               # r < 10: only the title


# ── TC-WHEEL-11 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_11_rnfl_total_caption_format():
    # caption = 4th return of SectorPanel._try_auto_rnfl
    _, _, _, cap95, _, _ = SectorPanel._try_auto_rnfl(ds_topcon("rnfl"))
    assert cap95 == "RNFL  ·  Total: 95 µm"

    _, _, _, cap_na, _, _ = SectorPanel._try_auto_rnfl(ds_topcon("na_values"))
    assert cap_na == "RNFL  ·  Total: n/a"

    ds = topcon_seq(rnfl_item(rnfl_payload(total=None)))
    _, _, _, cap_none, _, _ = SectorPanel._try_auto_rnfl(ds)
    assert cap_none == "RNFL"              # no Total fragment


# ── TC-WHEEL-12 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_12_macula_value_display_one_decimal(monkeypatch):
    vals = [30.25, 31.0, "n/a", 28.9, 27.44, 26.0]
    w = _sized(Macula6Widget, r=150)
    w.set_values(vals)
    texts = _drawn_texts(w, monkeypatch)
    for expect in ("30.2", "31.0", "n/a", "28.9", "27.4", "26.0"):
        assert expect in texts, f"{expect!r} not in {texts}"


# ── TC-WHEEL-13 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_13_macula_fovea_geometry_and_total(monkeypatch):
    # 1/2) fovea radius via the hit-test boundary: r=150 -> ir=30.
    big = _sized(Macula6Widget, r=150)
    got = _spy(big)
    _press(big, clock=0, dist=25)          # inside fovea
    assert got == []
    _press(big, clock=0, dist=40)          # outside fovea, inside ring
    assert got == [0]

    # r=20 -> ir floored at 6.
    small = _sized(Macula6Widget, r=20, allow_tiny=True)
    got2 = _spy(small)
    _press(small, clock=0, dist=4)         # inside floored fovea
    assert got2 == []
    _press(small, clock=0, dist=10)        # outside fovea, inside ring
    assert got2 == [0]

    # 3/4) total shown inside the fovea circle, rounded whole / marker text.
    big.set_total(280.4)
    assert "280" in _drawn_texts(big, monkeypatch)
    big.set_total("n/a")
    assert "n/a" in _drawn_texts(big, monkeypatch)


# ── TC-WHEEL-14 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_14_macula_caption_layer_and_total():
    ds = topcon_seq(macula_item(macula_payload(total=280), layer="GCL+"))
    _, _, cap, _, _ = SectorPanel._try_auto_macula(ds)
    assert cap == "GCL+  ·  Total: 280 µm"

    ds2 = topcon_seq(macula_item(macula_payload(na=True), include_layer=False))
    _, _, cap2, _, _ = SectorPanel._try_auto_macula(ds2)
    assert cap2 == "Macula6  ·  Total: n/a"


# ── TC-WHEEL-15 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cls", [RNFL12Widget, Macula6Widget])
@pytest.mark.parametrize("r", [9, 4])
def test_TC_WHEEL_15_degenerate_sizes_do_not_raise(cls, r, monkeypatch, caplog):
    w = _sized(cls, r=r, allow_tiny=True)
    w.set_values([50.0, "n/a"] + [None] * (cls.N - 2))
    if isinstance(w, RNFL12Widget):
        w.set_total(95.0)
    texts = _drawn_texts(w, monkeypatch)   # forces a repaint; must not raise
    assert texts == [cls.TITLE]            # below 10 px only the title is drawn
    assert "QPainter::begin" not in caplog.text


# ── TC-WHEEL-16 ──────────────────────────────────────────────────────────────

def test_TC_WHEEL_16_rnfl_sector_labels_strip_12_prefix(monkeypatch):
    expect = ["S", "SN", "NS", "N", "NI", "IN", "I", "IT", "TI", "T", "TS", "ST"]
    assert RNFL12Widget.SECTOR_LABELS == expect

    w = _sized(RNFL12Widget, r=150)
    w.set_values([80.0] * 12)
    texts = _drawn_texts(w, monkeypatch)
    for lbl in expect:
        assert lbl in texts
