"""Sector wheel widgets: the shared painting base and the two layouts."""

import math

from PyQt6.QtCore import Qt, QRectF, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget


class SectorWheel(QWidget):
    """Base class for sector wheel widgets."""

    TITLE = ""
    N = 0
    SECTOR_COLOR = QColor(62, 98, 132)
    SECTOR_EMPTY_COLOR = QColor(45, 45, 45)

    sector_clicked = pyqtSignal(int)   # emits sector index on left-click

    def __init__(self, parent=None):
        super().__init__(parent)
        self._values: list = [None] * self.N
        self._total: float | None = None
        self._editable = True
        self.setMinimumSize(160, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_editable(self, editable: bool):
        """Whether clicking a sector offers to change it.

        The cursor goes with the gesture: a pointing hand over a wheel that
        cannot be edited advertises an action the session does not have.
        """
        self._editable = editable
        self.setCursor(Qt.CursorShape.PointingHandCursor if editable
                       else Qt.CursorShape.ArrowCursor)

    def value(self, index: int):
        """The value shown in sector *index*: a float, the n/a marker, or None."""
        return self._values[index] if 0 <= index < len(self._values) else None

    def values(self) -> list:
        """A copy of every sector's value, in wheel order."""
        return list(self._values)

    def set_values(self, values: list):
        self._values = list(values[: self.N])
        while len(self._values) < self.N:
            self._values.append(None)
        self.update()

    def set_total(self, value: float | None):
        self._total = value
        self.update()

    def clear(self):
        self._values = [None] * self.N
        self._total = None
        self.update()

    def _color(self, i: int) -> QColor:
        v = self._values[i] if i < len(self._values) else None
        return self.SECTOR_COLOR if v is not None else self.SECTOR_EMPTY_COLOR

    def _geometry(self):
        """Return (cx, cy, r, title_h) for the current widget size."""
        title_h = 20
        m = 8
        side = min(self.width() - m * 2, self.height() - m * 2 - title_h)
        r = side // 2
        cx = self.width() // 2
        cy = title_h + m + r
        return cx, cy, r, title_h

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
        p.drawText(
            QRectF(tx - tw / 2 - 2, ty - th / 2, tw + 4, th),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )


class RNFL12Widget(SectorWheel):
    """12-sector RNFL thickness wheel (clock-face, CW from 12 o'clock).

    Sector order (sector 0 = 12→1 o'clock, clockwise):
        S, SN, NS, N, NI, IN, I, IT, TI, T, TS, ST
    Matches Topcon TSNIT JSON keys 12_S … 12_ST.
    """

    TITLE = "RNFL-12"
    N = 12
    # Abbreviated anatomical labels, clockwise from 12 o'clock
    SECTOR_LABELS = ["S", "SN", "NS", "N", "NI", "IN", "I", "IT", "TI", "T", "TS", "ST"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sector_labels: list[str] = list(self.SECTOR_LABELS)

    def sector_label(self, index: int) -> str:
        """The label drawn in sector *index*, or its number when it has none."""
        if 0 <= index < len(self._sector_labels):
            return self._sector_labels[index]
        return str(index)

    def set_sector_labels(self, labels: list[str]):
        self._sector_labels = list(labels[: self.N])
        while len(self._sector_labels) < self.N:
            self._sector_labels.append("")
        self.update()

    def clear(self):
        super().clear()
        self._sector_labels = list(self.SECTOR_LABELS)

    def mousePressEvent(self, event):
        if not self._editable or event.button() != Qt.MouseButton.LeftButton:
            return
        cx, cy, r, _ = self._geometry()
        dx = event.position().x() - cx
        dy = event.position().y() - cy
        if math.hypot(dx, dy) > r:
            return
        # atan2(-dy, dx) gives Qt CCW angle from 3 o'clock; convert to CW from top
        clock = (90 - math.degrees(math.atan2(-dy, dx)) + 360) % 360
        # Sectors are centred at hour positions; boundaries at half-hours (+15° offset)
        self.sector_clicked.emit(int((clock + 15) / 30) % self.N)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy, r, th = self._geometry()
        self._draw_title(p, self.width(), th)

        if r < 10:
            p.end()
            return

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        # Draw 12 pie sectors, each centred on its clock-hour position.
        # Offset +15° (CCW) so sector boundaries fall at half-hour marks.
        # e.g. I is centred at 6 o'clock → spans 5:30–6:30.
        for i in range(self.N):
            start_16 = int((105 - i * 30) * 16)  # Qt CCW from 3 o'clock
            span_16 = int(-30 * 16)               # negative = clockwise
            p.setBrush(QBrush(self._color(i)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPie(rect.toRect(), start_16, span_16)

        # Dividing lines at half-hour marks
        pen = QPen(QColor(255, 255, 255, 140))
        pen.setWidthF(0.8)
        p.setPen(pen)
        for i in range(self.N):
            a = math.radians(105 - i * 30)
            p.drawLine(cx, cy, int(cx + r * math.cos(a)), int(cy - r * math.sin(a)))

        # Outer ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(120, 120, 120), 1))
        p.drawEllipse(rect)

        if r >= 30:
            for i in range(self.N):
                center_deg = 90 - i * 30  # sector centre = exact hour position

                # Sector label near outer edge
                lbl_name = self._sector_labels[i] if i < len(self._sector_labels) else ""
                if lbl_name:
                    fn = QFont()
                    fn.setPixelSize(max(5, r // 11))
                    fn.setBold(True)
                    p.setFont(fn)
                    self._draw_label(p, cx, cy, r, 0.80, center_deg,
                                     lbl_name, QColor(255, 255, 255, 200))

                # Numeric value at mid-radius
                v = self._values[i] if i < len(self._values) else None
                if v is not None:
                    fv = QFont()
                    fv.setPixelSize(max(7, r // 8))
                    p.setFont(fv)
                    vlbl = f"{v:.0f}" if isinstance(v, (int, float)) else str(v)
                    self._draw_label(p, cx, cy, r, 0.56, center_deg,
                                     vlbl, QColor(255, 255, 255))

        p.end()


class Macula6Widget(SectorWheel):
    """6-sector Macula GCL wheel with S/NS/NI/I/TI/TS labels and fovea circle."""

    TITLE = "Macula-6"
    N = 6
    LABELS = ["S", "NS", "NI", "I", "TI", "TS"]
    # (Qt startAngle °, spanAngle °) — CCW from 3 o'clock, positive = CCW
    SECTORS = [
        (60, 60),   # S   — 11→1 o'clock
        (0, 60),    # NS  — 1→3 o'clock
        (300, 60),  # NI  — 3→5 o'clock
        (240, 60),  # I   — 5→7 o'clock
        (180, 60),  # TI  — 7→9 o'clock
        (120, 60),  # TS  — 9→11 o'clock
    ]
    # Centre angle for each sector label (Qt CCW degrees)
    LABEL_ANG = [90, 30, 330, 270, 210, 150]

    def mousePressEvent(self, event):
        if not self._editable or event.button() != Qt.MouseButton.LeftButton:
            return
        cx, cy, r, _ = self._geometry()
        ir = max(6, int(r * 0.20))
        dx = event.position().x() - cx
        dy = event.position().y() - cy
        d = math.hypot(dx, dy)
        if d > r or d <= ir:   # outside ring or inside fovea
            return
        clock = (90 - math.degrees(math.atan2(-dy, dx)) + 360) % 360
        # Sector boundaries at 30°, 90°, 150°, 210°, 270°, 330° CW from top
        self.sector_clicked.emit(int((clock + 30) / 60) % self.N)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy, r, th = self._geometry()
        self._draw_title(p, self.width(), th)

        if r < 10:
            p.end()
            return

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        # Sectors
        for i, (start, span) in enumerate(self.SECTORS):
            p.setBrush(QBrush(self._color(i)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPie(rect.toRect(), start * 16, span * 16)

        # Dividing lines at sector boundaries
        pen = QPen(QColor(255, 255, 255, 140))
        pen.setWidthF(0.8)
        p.setPen(pen)
        for start, _ in self.SECTORS:
            a = math.radians(start)
            p.drawLine(cx, cy, int(cx + r * math.cos(a)), int(cy - r * math.sin(a)))

        # Outer ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(120, 120, 120), 1))
        p.drawEllipse(rect)

        # Inner fovea circle (~17 % of r, matching SVG ratio 5/29)
        ir = max(6, int(r * 0.20))
        inner_rect = QRectF(cx - ir, cy - ir, ir * 2, ir * 2)
        p.setBrush(QBrush(QColor(42, 42, 42)))
        p.setPen(QPen(QColor(200, 200, 200, 160), 0.8))
        p.drawEllipse(inner_rect)

        # Total value inside fovea circle
        if self._total is not None:
            ft = QFont()
            ft.setPixelSize(max(6, ir * 2 // 3))
            ft.setBold(True)
            p.setFont(ft)
            p.setPen(QColor(220, 220, 220))
            tlbl = f"{self._total:.0f}" if isinstance(self._total, (int, float)) else str(self._total)
            p.drawText(
                QRectF(cx - ir, cy - ir, ir * 2, ir * 2),
                Qt.AlignmentFlag.AlignCenter,
                tlbl,
            )

        if r >= 30:
            for i, la in enumerate(self.LABEL_ANG):
                # Sector abbreviation near outer edge
                fn = QFont()
                fn.setPixelSize(max(6, r // 9))
                fn.setBold(True)
                p.setFont(fn)
                self._draw_label(p, cx, cy, r, 0.76, la,
                                 self.LABELS[i], QColor(255, 255, 255, 220))

                # Value between label and fovea
                v = self._values[i] if i < len(self._values) else None
                if v is not None:
                    fv = QFont()
                    fv.setPixelSize(max(7, r // 7))
                    p.setFont(fv)
                    vlbl = f"{v:.1f}" if isinstance(v, float) else str(v)
                    self._draw_label(p, cx, cy, r, 0.50, la, vlbl, QColor(255, 255, 255))

        p.end()
