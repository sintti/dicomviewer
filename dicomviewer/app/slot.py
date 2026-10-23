"""One viewing slot: a file, and everything the window shows of it.

Redesign step 10 gathered what belongs to one file into one object: the
document (the dataset, where it lives, whether it has unsaved edits), the
image with its frame and window/level, the sector analysis, and the tags with
their panel and its open, rail or hidden state. Step 11 puts two of them side
by side. Each then wears a header naming its letter and file; the active one,
which the file strip loads into, carries the accent line along its top. Step
13 adds four in a 2 by 2 grid, and one large beside two small; a window too
narrow for two columns stacks them in one.

What is not a slot's stays the window's: the title bar, the file strip, the
header strip, the status bar, and the tag filter, which applies to every slot
and sits in the active one's panel.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSizePolicy,
    QSplitter, QTabWidget, QToolTip, QVBoxLayout, QWidget,
)

from dicomviewer.app.document import Document
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.problems_view import counts_text
from dicomviewer.ui.tag_tree import DicomTagTree
from dicomviewer.ui.tags_panel import (
    TAGS_PANEL_MIN_WIDTH, TagsDock, TagsPanel, TagsRail,
)

#: The letters slots are called by, which the file strip's badges will match.
SLOT_LETTERS = ("A", "B", "C", "D")

#: Design system size ``size-slot-header``.
SLOT_HEADER_HEIGHT = 32

#: Each layout, by how many slots it shows: where each slot goes, as (row,
#: column, rows spanned), and how the columns share the width. 3 is one
#: large slot beside two small ones, the large one three fifths wide: near
#: the ``layout-1-2`` icon's 7 to 4, and leaving the small ones room for an
#: image beside their tags.
GRIDS = {
    1: ([(0, 0, 1)], (1,)),
    2: ([(0, 0, 1), (0, 1, 1)], (1, 1)),
    4: ([(0, 0, 1), (0, 1, 1), (1, 0, 1), (1, 1, 1)], (1, 1)),
    3: ([(0, 0, 2), (0, 1, 1), (1, 1, 1)], (3, 2)),
}
#: A column narrower than this leaves too little beside the tags to see, so
#: the slots stack in one column instead.
SLOT_MIN_WIDTH = 560
#: Stacked, each slot is at least this tall, room for its header, tabs, an
#: image worth looking at and the window/level sliders; the column scrolls.
STACKED_MIN_HEIGHT = 360


class KeyPassingScrollArea(QScrollArea):
    """A scroll area that leaves the keys to the window.

    A scroll area spends the arrow keys on scrolling whenever a child passes
    them up, and Left and Right are the window's, to switch files (step 5).
    """

    def keyPressEvent(self, event):
        event.ignore()


class SlotHeader(QAbstractButton):
    """The slot's letter badge, file name and series; clicking it activates.

    With findings, their error and warning counts sit between the series and
    the source (D1); clicking those opens the Problems tab too.
    """

    #: The counts were clicked (after ``clicked``, which activates the slot).
    problems_clicked = Signal()

    def __init__(self, letter: str, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.active = False
        self.name = ""
        self.series = ""
        self.source = ""
        self.errors = 0
        self.warnings = 0
        #: Unsaved changes in the file (D7).
        self.changes = 0
        #: Where the counts were last drawn; empty when they were not.
        self.counts_rect = QRect()
        self.setFixedHeight(SLOT_HEADER_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(f"Make slot {letter} active")
        self._describe()

    def show_file(self, name: str, series: str, source: str = ""):
        self.name, self.series, self.source = name, series, source
        self._describe()
        self.update()

    def set_active(self, active: bool):
        self.active = active
        self._describe()
        self.update()

    def show_counts(self, errors: int, warnings: int):
        """The open file's findings; shown only when there is one at least."""
        self.errors, self.warnings = errors, warnings
        self._describe()
        self.update()

    def show_changes(self, changes: int):
        """The file's unsaved changes, said after its description (D7)."""
        self.changes = changes
        self._describe()
        self.update()

    @property
    def changes_text(self) -> str:
        n = self.changes
        return f"{n} unsaved change{'' if n == 1 else 's'}" if n and self.name else ""

    def _describe(self):
        what = f"{self.name}, {self.source}" if self.name and self.source else (
            self.name or "empty")
        problems = (f", {counts_text(self.errors, self.warnings)}"
                    if self.errors or self.warnings else "")
        changes = f", {self.changes_text}" if self.changes_text else ""
        self.setAccessibleName(f"Slot {self.letter}, {what}{changes}{problems}"
                               f"{', active' if self.active else ''}")

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip and self.counts_rect.contains(event.pos()):
            QToolTip.showText(event.globalPos(), f"{counts_text(self.errors, self.warnings)}. "
                              "Show problems", self)
            return True
        return super().event(event)

    def mouseReleaseEvent(self, event):
        on_counts = (event.button() == Qt.MouseButton.LeftButton and self.isDown()
                     and self.counts_rect.contains(event.position().toPoint()))
        super().mouseReleaseEvent(event)
        if on_counts:
            self.problems_clicked.emit()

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
        right = self.width() - 8
        font = QFont(self.font())
        font.setPixelSize(12)
        if self.name and self.source:
            # Where the file came from, at the right end: local, or which PACS.
            p.setFont(font)
            p.setPen(color("fg-muted"))
            width = min(p.fontMetrics().horizontalAdvance(self.source) + 2, (right - x) // 3)
            source = p.fontMetrics().elidedText(self.source, Qt.TextElideMode.ElideRight, width)
            p.drawText(QRect(right - width, 1, width, self.height() - 1),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, source)
            right -= width + 12
        self.counts_rect = QRect()
        if self.name and (self.errors or self.warnings):
            # The findings, before the source; each count in fg-strong.
            p.setFont(font)
            metrics = p.fontMetrics()
            width = (16 + 4 + metrics.horizontalAdvance(str(self.errors)) + 8
                     + 16 + 4 + metrics.horizontalAdvance(str(self.warnings)))
            if width < (right - x) // 2:
                theme = themes.active_theme()
                left = right - width
                self.counts_rect = QRect(left - 4, 4, width + 8, self.height() - 8)
                top = (self.height() - 16) // 2
                for name, token, count in (("error", "error-fg", self.errors),
                                           ("alert", "warning-fg", self.warnings)):
                    icon(name, theme[token]).paint(p, QRect(left, top, 16, 16))
                    left += 20
                    p.setPen(color("fg-strong"))
                    p.drawText(QRect(left, 1, width, self.height() - 1),
                               Qt.AlignmentFlag.AlignVCenter, str(count))
                    left += metrics.horizontalAdvance(str(count)) + 8
                right -= width + 12
        room = right - x
        if self.name:
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(color("fg-strong"))
            name = p.fontMetrics().elidedText(self.name, Qt.TextElideMode.ElideMiddle, room)
            text = QRect(x, 1, room, self.height() - 1)
            p.drawText(text, Qt.AlignmentFlag.AlignVCenter, name)
            x += p.fontMetrics().horizontalAdvance(name) + 8
            room = right - x
            font.setWeight(QFont.Weight.Normal)
        if self.series or not self.name or self.changes_text:
            p.setFont(font)
            p.setPen(color("fg-muted"))
            series = self.series if self.name else "No file: choose one in the strip"
            if self.changes_text:
                series = " · ".join(t for t in (series, self.changes_text) if t)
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
        # The wheels need more height than a small slot has (step 13): they
        # scroll there rather than make every slot as tall as they are.
        sectors = KeyPassingScrollArea()
        sectors.setObjectName(themes.VIEWPORT)
        sectors.setFrameShape(QFrame.Shape.NoFrame)
        sectors.setWidgetResizable(True)
        sectors.setWidget(self.sector_panel)
        self.tabs.addTab(sectors, "Sector Analysis")
        self.tabs.setTabVisible(1, False)    # until a file has sector data (SRS-082)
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

        # Everything under the header, which a maximised bottom panel folds
        # away: the slots keep their headers, to choose between (D1).
        self.body = QWidget()
        views = QHBoxLayout(self.body)
        views.setContentsMargins(0, 0, 0, 0)
        views.setSpacing(0)
        views.addWidget(self.splitter, stretch=1)
        views.addWidget(self.tags_rail)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(self.body, stretch=1)
        layout.addStretch()     # under the header while the body is folded away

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
            self.header.show_counts(0, 0)
            self.header.show_changes(0)
            self.header.show_file("", "")
            return
        result = doc.validation
        self.header.show_counts(result.errors if result is not None else 0,
                                result.warnings if result is not None else 0)
        name = ("• " if doc.modified else "") + os.path.basename(doc.path)
        self.header.show_changes(doc.unsaved_steps if doc.modified else 0)
        series = doc.label          # an image or a PDF: what it is
        if doc.dataset is not None:
            try:
                series = str(doc.dataset.get("SeriesDescription", "") or "").strip()
            except Exception:
                series = ""     # a value lenient reading let through undecoded
        self.header.show_file(name, series, doc.source)


class SlotGrid(KeyPassingScrollArea):
    """The slots on screen, arranged as the layout says, a border between them.

    A scroll area, so that slots stacked in one column on a short window
    scroll rather than make the window taller than the screen.
    """

    def __init__(self, slots: list[Slot], parent=None):
        super().__init__(parent)
        self.slots = slots
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName(themes.SLOT_GRID)
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._grid = QGridLayout(body)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(1)
        self.setWidget(body)
        self.layout_count = 1
        #: Whether the slots are in one column because the window is narrow.
        self.stacked = False
        #: Whether the slots are folded to their headers, under a maximised
        #: bottom panel (D1): then a stacked slot needs no useful height.
        self.folded = False
        for slot in slots:
            self.adopt(slot)

    def adopt(self, slot: Slot):
        """Make *slot* the grid's, hidden until a layout shows it.

        Owned by the grid whether or not a layout has placed it, so that a
        slot no layout has shown yet goes with the window rather than outlive
        it as a window of its own.
        """
        slot.setParent(self.widget())
        slot.hide()

    def arrange(self, count: int):
        """Show the first *count* slots in the grid for that many."""
        self.layout_count = count
        self._place()

    def _would_stack(self) -> bool:
        columns = len(GRIDS[self.layout_count][1])
        return columns > 1 and self.width() < columns * SLOT_MIN_WIDTH

    def _place(self):
        cells, stretches = GRIDS[self.layout_count]
        self.stacked = self._would_stack()
        for slot in self.slots:
            self._grid.removeWidget(slot)
        for i in range(len(self.slots)):
            self._grid.setRowStretch(i, 0)
            self._grid.setColumnStretch(i, 0)
        for index, slot in enumerate(self.slots):
            if index >= len(cells):
                slot.hide()
                continue
            row, column, span = (index, 0, 1) if self.stacked else cells[index]
            # Stacked, the slots would share the height until none was of
            # use: they keep a useful height and the column scrolls instead.
            slot.setMinimumHeight(STACKED_MIN_HEIGHT if self.stacked and not self.folded else 0)
            self._grid.addWidget(slot, row, column, span, 1)
            self._grid.setRowStretch(row, 1)
            self._grid.setColumnStretch(column, 1 if self.stacked else stretches[column])
            slot.show()

    def set_folded(self, folded: bool):
        """Fold every slot to its header, or open them again."""
        self.folded = folded
        for slot in self.slots:
            slot.body.setVisible(not folded)
        self._place()

    def reveal(self, slot: Slot):
        """Scroll *slot* into view, if the column has scrolled it out."""
        if self.stacked and slot.isVisible():
            self.widget().layout().activate()
            self.ensureWidgetVisible(slot, 0, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._would_stack() != self.stacked:
            self._place()
