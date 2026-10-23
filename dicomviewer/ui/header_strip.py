"""The header summary strip: whose scan this is, and what made it.

Renders what :mod:`dicomviewer.core.header` extracts. The length cap lives
here rather than in the core module because it exists to stop one long value
squeezing its neighbours out of the row — a layout concern, not a semantic
one — and the tooltip always carries the value in full.
"""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy

from dicomviewer.core.header import header_summary
from dicomviewer.ui.plain_text import plain_label, plain_tooltip
from dicomviewer.ui.theme import HEADER_CAPTION, HEADER_STRIP

MAX_FIELD_LENGTH = 48


class HeaderSummaryStrip(QFrame):
    """A compact, always-visible row identifying the open dataset."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(HEADER_STRIP)
        # One row of text: hug it, or the vertical layout hands the strip
        # space the tree and the image panel should have had.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(16)

        self._cells: list[tuple[QLabel, QLabel]] = []
        for field in header_summary(None):
            caption = QLabel(f"{field.label}:")
            caption.setObjectName(HEADER_CAPTION)
            value = plain_label()
            layout.addWidget(caption)
            layout.addWidget(value)
            self._cells.append((caption, value))
        layout.addStretch(1)

        self.load_dataset(None)

    def load_dataset(self, ds):
        """Show the summary of *ds*; ``None`` reads as no file open."""
        for (caption, value), field in zip(self._cells, header_summary(ds)):
            value.setText(_truncated(field.value))
            text = f"{field.source}\n{field.value}"
            if field.stored:
                text += f"\n{field.stored}"
            tooltip = plain_tooltip(text)
            caption.setToolTip(tooltip)
            value.setToolTip(tooltip)


def _truncated(text: str) -> str:
    if len(text) > MAX_FIELD_LENGTH:
        return text[:MAX_FIELD_LENGTH] + "…"
    return text
