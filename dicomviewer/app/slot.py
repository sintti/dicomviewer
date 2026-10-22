"""One viewing slot: a file, and everything the window shows of it.

Redesign step 10. The plan's later steps put up to four files side by side,
each in its own slot. This step only gathers what belongs to one file into one
object, so that a second slot is a second instance rather than a second copy
of the window's code: the document (the dataset, where it lives, whether it
has unsaved edits), the image with its frame and window/level, the sector
analysis, and the tags with their panel and its open, rail or hidden state.

What is not a slot's stays the window's: the title bar, the file strip, the
header strip, the status bar, and the tag filter, which applies to every slot.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QTabWidget, QWidget

from dicomviewer.app.document import Document
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.tag_tree import DicomTagTree
from dicomviewer.ui.tags_panel import (
    TAGS_PANEL_MIN_WIDTH, TagsDock, TagsPanel, TagsRail,
)

#: The letters slots are called by, which the file strip's badges will match.
SLOT_LETTERS = ("A", "B", "C", "D")


class Slot(QWidget):
    """A file's views: the image or sector tabs, and the tags beside them."""

    def __init__(self, letter: str, editable: bool, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.setObjectName(f"slot{letter}")
        self.setAccessibleName(f"Slot {letter}")

        #: The file this slot shows. Every edit is announced through it, so
        #: each view is refreshed whichever view made the edit.
        self.document = Document(self)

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

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.splitter, stretch=1)
        layout.addWidget(self.tags_rail)

    def set_editable(self, editable: bool):
        """Whether the slot's views offer to change its file."""
        self.tag_tree.set_editable(editable)
        self.sector_panel.set_editable(editable)
