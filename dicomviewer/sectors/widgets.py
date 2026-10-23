"""Sector figures, each drawn from a layout definition (D8, SRS-081).

One widget draws every layout -- rings, sectors, labels and values -- from a
:class:`~dicomviewer.sectors.layouts.Layout`. ``RNFL12Widget`` and
``Macula6Widget`` are that widget with the two Topcon layouts, as the wheels
of SRS-030 to 032 always were.
"""

import math

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from dicomviewer.sectors.layouts import (
    MACULA_6, RNFL_12, Layout, ring_radii, sector_at, shown_deg,
)
from dicomviewer.ui import theme as themes

#: Room around a framed figure for the S / I / N / T letters outside it.
COMPASS_MARGIN = 18


class SectorFigure(QWidget):
    """A layout's figure: click a sector to edit it, where the panel allows."""

    LAYOUT: Layout | None = None
    SECTOR_COLOR = QColor(62, 98, 132)
    SECTOR_EMPTY_COLOR = QColor(45, 45, 45)
    CENTRE_COLOR = QColor(42, 42, 42)

    sector_clicked = Signal(int)   # emits the value index on left-click
    #: After the values or the total change.
    changed = Signal()

    def __init__(self, layout: Layout | None = None, parent=None):
        super().__init__(parent)
        self.layout_def = layout or self.LAYOUT
        self.N = self.layout_def.count
        self.TITLE = self.layout_def.title
        self._values: list = [None] * self.N
        self._total: float | str | None = None
        self._labels: list[str] = list(self.layout_def.labels)
        self._editable = True
        #: Nasal on the left: a left eye's fundus figure (D8).
        self._mirrored = False
        #: In a card: no title of its own, and the S / I / N / T letters.
        self._framed = False
        self.setMinimumSize(160, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # ── State ────────────────────────────────────────────────────────────────

    def set_editable(self, editable: bool):
        """Whether clicking a sector offers to change it.

        The cursor goes with the gesture: a pointing hand over a figure that
        cannot be edited advertises an action the session does not have.
        """
        self._editable = editable
        self.setCursor(Qt.CursorShape.PointingHandCursor if editable
                       else Qt.CursorShape.ArrowCursor)

    def set_framed(self, framed: bool):
        """Drawn in a card: the card's header names it, and the letters
        outside the figure say which side is which."""
        self._framed = framed
        self.update()

    def set_mirrored(self, mirrored: bool):
        """Nasal on the left, as a left eye's fundus image has it."""
        self._mirrored = mirrored
        self.update()

    @property
    def mirrored(self) -> bool:
        return self._mirrored

    def sector_label(self, index: int) -> str:
        """The label of sector *index*, or its number when it has none."""
        if 0 <= index < len(self._labels) and self._labels[index]:
            return self._labels[index]
        return str(index)

    def value(self, index: int):
        """The value shown in sector *index*: a float, the n/a marker, or None."""
        return self._values[index] if 0 <= index < len(self._values) else None

    def values(self) -> list:
        """A copy of every sector's value, in layout order."""
        return list(self._values)

    def total(self):
        return self._total

    def set_values(self, values: list):
        self._values = list(values[: self.N])
        while len(self._values) < self.N:
            self._values.append(None)
        self.update()
        self.changed.emit()

    def set_total(self, value: float | None):
        self._total = value
        self.update()
        self.changed.emit()

    def clear(self):
        self._values = [None] * self.N
        self._total = None
        self.update()
        self.changed.emit()

    # ── Geometry ─────────────────────────────────────────────────────────────

    def _geometry(self):
        """Return (cx, cy, r, title_h) for the current widget size."""
        if self._framed:
            m = COMPASS_MARGIN
            side = min(self.width(), self.height()) - m * 2
            return self.width() // 2, self.height() // 2, max(side, 0) // 2, 0
        title_h = 20
        m = 8
        side = min(self.width() - m * 2, self.height() - m * 2 - title_h)
        r = side // 2
        return self.width() // 2, title_h + m + r, r, title_h

    def _color(self, i: int) -> QColor:
        v = self._values[i] if i < len(self._values) else None
        return self.SECTOR_COLOR if v is not None else self.SECTOR_EMPTY_COLOR

    def _fill(self, i: int) -> QColor:
        """One neutral fill per ring, lighter toward the centre."""
        color = self._color(i)
        if color == self.SECTOR_EMPTY_COLOR:
            return color
        rings = len(self.layout_def.rings)
        return color.lighter(100 + 14 * (rings - 1 - self.layout_def.ring_of(i)))

    def _qt_deg(self, clock: float) -> float:
        """A clockwise-from-12 angle as Qt's counter-clockwise-from-3 one, drawn."""
        return 90 - shown_deg(clock, self._mirrored)

    def mousePressEvent(self, event):
        if not self._editable or event.button() != Qt.MouseButton.LeftButton:
            return
        cx, cy, r, _ = self._geometry()
        if r <= 0:
            return
        index = sector_at(self.layout_def, event.position().x() - cx,
                          event.position().y() - cy, r, self._mirrored)
        if index is not None:
            self.sector_clicked.emit(index)

    # ── Painting ─────────────────────────────────────────────────────────────

    def _draw_title(self, p: QPainter, w: int, title_h: int):
        p.setPen(QColor(190, 190, 190))
        f = QFont()
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.drawText(0, 0, w, title_h, Qt.AlignmentFlag.AlignCenter, self.TITLE)

    def _draw_label(self, p: QPainter, cx: int, cy: int, r: int,
                    frac: float, angle_deg: float, text: str, color: QColor):
        """Draw a text label centred at (frac*r) from centre along angle_deg."""
        a = math.radians(angle_deg)
        tx = cx + frac * r * math.cos(a)
        ty = cy - frac * r * math.sin(a)
        p.setPen(color)
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        p.drawText(QRectF(tx - tw / 2 - 2, ty - th / 2, tw + 4, th),
                   Qt.AlignmentFlag.AlignCenter, text)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy, r, th = self._geometry()
        if not self._framed:
            self._draw_title(p, self.width(), th)
        if r < 10:
            p.end()
            return
        layout = self.layout_def
        radii = ring_radii(layout, r)
        self._draw_rings(p, cx, cy, radii)
        if layout.centre == "total" and layout.sectors[0] == 0 and self._total is not None:
            self._draw_centre_total(p, cx, cy, radii[0])
        if r >= 30:
            self._draw_texts(p, cx, cy, r, radii)
            if self._framed:
                self._draw_compass(p, cx, cy, r)
        p.end()

    def _draw_rings(self, p: QPainter, cx: int, cy: int, radii: list):
        layout = self.layout_def
        lines = QPen(QColor(0, 0, 0))
        lines.setWidthF(1.2)
        for ring in reversed(range(len(radii))):
            rr = radii[ring]
            rect = QRectF(cx - rr, cy - rr, rr * 2, rr * 2)
            n = layout.sectors[ring]
            first = layout.first_of(ring)
            if n == 0:
                p.setBrush(QBrush(self.CENTRE_COLOR))
                p.setPen(QPen(QColor(200, 200, 200, 160), 0.8))
                p.drawEllipse(rect)
                continue
            p.setPen(Qt.PenStyle.NoPen)
            if n == 1:
                p.setBrush(QBrush(self._fill(first)))
                p.drawEllipse(rect)
            else:
                sweep = 1 if self._mirrored else -1
                for i in range(first, first + n):
                    start, width = layout.span(i)
                    p.setBrush(QBrush(self._fill(i)))
                    p.drawPie(rect, int(self._qt_deg(start) * 16), int(sweep * width * 16))
                inner = radii[ring - 1] if ring > 0 else 0
                p.setPen(lines)
                for i in range(first, first + n):
                    a = math.radians(self._qt_deg(layout.span(i)[0]))
                    p.drawLine(int(cx + inner * math.cos(a)), int(cy - inner * math.sin(a)),
                               int(cx + rr * math.cos(a)), int(cy - rr * math.sin(a)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(120, 120, 120) if ring == len(radii) - 1 else lines.color(),
                          1 if ring == len(radii) - 1 else 1.2))
            p.drawEllipse(rect)
        if layout.sectors[0] == 1:
            # The centre subfield is the value read most often (D8).
            dashed = QPen(themes.color("overlay-fg"), 1, Qt.PenStyle.DashLine)
            p.setPen(dashed)
            p.setBrush(Qt.BrushStyle.NoBrush)
            rr = radii[0]
            p.drawEllipse(QRectF(cx - rr, cy - rr, rr * 2, rr * 2))

    def _draw_centre_total(self, p: QPainter, cx: int, cy: int, ir: float):
        ft = QFont()
        ft.setPixelSize(max(6, int(ir) * 2 // 3))
        ft.setBold(True)
        p.setFont(ft)
        p.setPen(QColor(220, 220, 220))
        total = self._total
        text = f"{total:.0f}" if isinstance(total, (int, float)) else str(total)
        p.drawText(QRectF(cx - ir, cy - ir, ir * 2, ir * 2), Qt.AlignmentFlag.AlignCenter, text)

    def _draw_texts(self, p: QPainter, cx: int, cy: int, r: int, radii: list):
        layout = self.layout_def
        label_font = QFont()
        label_font.setPixelSize(max(6, r // layout.label_px))
        label_font.setBold(True)
        value_font = QFont()
        value_font.setPixelSize(max(7, r // layout.value_px))
        for i in range(self.N):
            ring = layout.ring_of(i)
            whole = layout.sectors[ring] == 1
            angle = self._qt_deg(layout.centre_deg(i))
            if layout.label_frac is not None and self._labels[i] and not whole:
                p.setFont(label_font)
                self._draw_label(p, cx, cy, r, layout.label_frac, angle,
                                 self._labels[i], QColor(255, 255, 255, 210))
            text = layout.format(self._values[i])
            if not text:
                continue
            if whole:
                frac = 0.0
            elif layout.value_frac is not None:
                frac = layout.value_frac
            else:
                inner = radii[ring - 1] if ring > 0 else 0
                frac = (inner + radii[ring]) / 2 / r
            p.setFont(value_font)
            self._draw_label(p, cx, cy, r, frac, angle, text, QColor(255, 255, 255))

    def _draw_compass(self, p: QPainter, cx: int, cy: int, r: int):
        """S / I / N / T outside the outer ring; nasal where the eye puts it."""
        font = QFont()
        font.setPixelSize(10)
        font.setBold(True)
        p.setFont(font)
        nasal, temporal = ("T", "N") if self._mirrored else ("N", "T")
        frac = (r + COMPASS_MARGIN / 2) / r
        for text, angle in (("S", 90), ("I", 270), (nasal, 0), (temporal, 180)):
            self._draw_label(p, cx, cy, r, frac, angle, text, QColor(190, 190, 190))


#: The base every figure shares, as SRS-030 to 032 name it.
SectorWheel = SectorFigure


class RNFL12Widget(SectorFigure):
    """12-sector RNFL thickness wheel (clock-face, CW from 12 o'clock).

    Sector order (sector 0 = 12 o'clock, clockwise for a right eye):
        S, SN, NS, N, NI, IN, I, IT, TI, T, TS, ST
    Matches Topcon TSNIT JSON keys 12_S … 12_ST.
    """

    LAYOUT = RNFL_12
    TITLE = RNFL_12.title
    N = RNFL_12.count
    SECTOR_LABELS = list(RNFL_12.labels)

    def __init__(self, parent=None):
        super().__init__(self.LAYOUT, parent)

    def set_sector_labels(self, labels: list[str]):
        self._labels = list(labels[: self.N])
        while len(self._labels) < self.N:
            self._labels.append("")
        self.update()

    def clear(self):
        self._labels = list(self.SECTOR_LABELS)
        super().clear()


class Macula6Widget(SectorFigure):
    """6-sector Macula wheel with S/NS/NI/I/TI/TS labels and the fovea circle."""

    LAYOUT = MACULA_6
    TITLE = MACULA_6.title
    N = MACULA_6.count
    LABELS = list(MACULA_6.labels)

    def __init__(self, parent=None):
        super().__init__(self.LAYOUT, parent)
