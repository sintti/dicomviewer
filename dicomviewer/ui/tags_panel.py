"""The tags panel: the tag tree under a ``Tags`` heading, beside the image.

Redesign step 7. The panel sits to the right of the image, inside the viewer
area, and is ``size-tags-panel`` wide to begin with; the splitter between them
still moves. Folding it to a rail is step 8, and the filter moves into it with
step 9.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from dicomviewer.ui import theme as themes

#: Design system sizes: ``size-tags-panel`` and the panel heading's height.
TAGS_PANEL_WIDTH = 320
TAGS_HEAD_HEIGHT = 32
#: Narrower than this the two-line rows say too little to be worth showing.
TAGS_PANEL_MIN_WIDTH = 220


class TagsPanel(QWidget):
    """A heading over *tree*."""

    def __init__(self, tree: QWidget, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.TAGS_PANEL)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.tree = tree

        self.head = QFrame()
        self.head.setObjectName(themes.TAGS_PANEL_HEAD)
        self.head.setFixedHeight(TAGS_HEAD_HEIGHT)
        head = QHBoxLayout(self.head)
        head.setContentsMargins(12, 0, 4, 0)
        self.label = QLabel("TAGS")
        self.label.setObjectName(themes.TAGS_PANEL_LABEL)
        self.label.setAccessibleName("Tags")
        head.addWidget(self.label)
        head.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.head)
        layout.addWidget(tree, stretch=1)
