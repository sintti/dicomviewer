"""One viewing slot: a file, and everything the window shows of it.

Redesign step 10 gathered what belongs to one file into one object: the
document (the dataset, where it lives, whether it has unsaved edits), the
image with its frame and window/level, the sector analysis, and the tags with
their panel and its open, rail or hidden state. Step 11 puts two of them side
by side. Each then wears a header naming its letter and file; the active one,
which the file strip loads into, carries the accent line along its top.

What is not a slot's stays the window's: the title bar, the file strip, the
header strip, the status bar, and the tag filter, which applies to every slot
and sits in the active one's panel.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QHBoxLayout, QSizePolicy, QSplitter, QTabWidget,
    QVBoxLayout, QWidget,
)

from dicomviewer.app.document import Document
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.ui import theme as themes
from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.tag_tree import DicomTagTree
from dicomviewer.ui.tags_panel import (
    TAGS_PANEL_MIN_WIDTH, TagsDock, TagsPanel, TagsRail,
)

#: The letters slots are called by, which the file strip's badges will match.
SLOT_LETTERS = ("A", "B", "C", "D")

#: Design system size ``size-slot-header``.
SLOT_HEADER_HEIGHT = 32


class SlotHeader(QAbstractButton):
    """The slot's letter badge, file name and series; clicking it activates."""

    def __init__(self, letter: str, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.active = False
        self.name = ""
        self.series = ""
        self.setFixedHeight(SLOT_HEADER_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(f"Make slot {letter} active")
        self._describe()

    def show_file(self, name: str, series: str):
        self.name, self.series = name, series
        self._describe()
        self.update()

    def set_active(self, active: bool):
        self.active = active
        self._describe()
        self.update()

    def _describe(self):
        what = self.name or "empty"
        self.setAccessibleName(
            f"Slot {self.letter}, {what}{', active' if self.active else ''}")

    def sizeHint(self) -> QSize:
        return QSize(200, SLOT_HEADER_HEIGHT)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        color = themes.color
        p = QPainter(self)
        p.fillRect(self.rect(), color("chrome-bg"))
        if self.underMouse() or self.isDown():
            p.fillRect(self.rect(), color("hover"))
        p.setPen(color("border"))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        if self.active:
            p.fillRect(0, 0, self.width(), 2, color("accent"))

        # The badge: the letter the file strip's previews will carry (step 12).
        font = QFont(self.font())
        font.setPixelSize(10)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        badge = QRect(10, (self.height() - 16) // 2 + 1, 18, 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("btn-bg"))
        p.drawRoundedRect(badge, 3, 3)
        p.setPen(color("btn-fg"))
        p.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.letter)

        x = badge.right() + 9
        room = self.width() - x - 8
        font = QFont(self.font())
        font.setPixelSize(12)
        if self.name:
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(color("fg-strong"))
            name = p.fontMetrics().elidedText(self.name, Qt.TextElideMode.ElideMiddle, room)
            text = QRect(x, 1, room, self.height() - 1)
            p.drawText(text, Qt.AlignmentFlag.AlignVCenter, name)
            x += p.fontMetrics().horizontalAdvance(name) + 8
            room = self.width() - x - 8
            font.setWeight(QFont.Weight.Normal)
        if self.series or not self.name:
            p.setFont(font)
            p.setPen(color("fg-muted"))
            series = self.series if self.name else "No file: choose one in the strip"
            series = p.fontMetrics().elidedText(series, Qt.TextElideMode.ElideRight, room)
            p.drawText(QRect(x, 1, max(room, 0), self.height() - 1),
                       Qt.AlignmentFlag.AlignVCenter, series)
        if self.hasFocus():
            p.setPen(color("accent"))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.rect().adjusted(1, 3, -2, -3))
        p.end()


class Slot(QWidget):
    """A file's views: the image or sector tabs, and the tags beside them."""

    def __init__(self, letter: str, editable: bool, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.setObjectName(f"slot{letter}")
        self.setAccessibleName(f"Slot {letter}")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        #: The file this slot shows. Every edit is announced through it, so
        #: each view is refreshed whichever view made the edit.
        self.document = Document(self)

        # Shown once there is more than one slot to tell apart (step 11).
        self.header = SlotHeader(letter)
        self.header.hide()

        # Image (left) | tags panel (right), the tags beside the pixels they
        # describe (step 7).
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        # Tabbed view (Image / Sector Analysis)
        self.tabs = QTabWidget()
        self.image_panel = DicomImagePanel()
        self.tabs.addTab(self.image_panel, "Image")
        self.sector_panel = SectorPanel(editable=editable)
        self.tabs.addTab(self.sector_panel, "Sector Analysis")
        self.splitter.addWidget(self.tabs)

        self.tag_tree = DicomTagTree(editable=editable)
        self.tags_panel = TagsPanel(self.tag_tree)
        self.tags_panel.setMinimumWidth(TAGS_PANEL_MIN_WIDTH)
        self.splitter.addWidget(self.tags_panel)
        # Folded, the tags are a rail beside the splitter rather than in it: a
        # fixed-width strip has no business on a handle that drags (step 8).
        self.tags_rail = TagsRail()
        self.tags_dock = TagsDock(self.tags_panel, self.tags_rail, self.splitter, self)

        # A wider window widens the image; the panel keeps its width.
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)

        views = QHBoxLayout()
        views.setContentsMargins(0, 0, 0, 0)
        views.setSpacing(0)
        views.addWidget(self.splitter, stretch=1)
        views.addWidget(self.tags_rail)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addLayout(views, stretch=1)

    def setting(self, key: str) -> str:
        """Where this slot keeps *key*: slot A under the name it always had."""
        return key if self.letter == SLOT_LETTERS[0] else f"{key}_{self.letter}"

    def set_editable(self, editable: bool):
        """Whether the slot's views offer to change its file."""
        self.tag_tree.set_editable(editable)
        self.sector_panel.set_editable(editable)

    def set_active(self, active: bool):
        """Mark this slot as the one the strip loads into."""
        self.header.set_active(active)

    def show_header(self, shown: bool):
        self.header.setVisible(shown)

    def refresh_header(self):
        """Name the file in the header, marked • while it has unsaved edits."""
        doc = self.document
        if not doc.path:
            self.header.show_file("", "")
            return
        name = ("• " if doc.modified else "") + os.path.basename(doc.path)
        series = ""
        if doc.dataset is not None:
            try:
                series = str(doc.dataset.get("SeriesDescription", "") or "").strip()
            except Exception:
                series = ""     # a value lenient reading let through undecoded
        self.header.show_file(name, series)
