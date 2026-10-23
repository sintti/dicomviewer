"""The header summary strip: whose scan this is, and what made it.

Renders what :mod:`dicomviewer.core.header` extracts. The length cap lives
here rather than in the core module because it exists to stop one long value
squeezing its neighbours out of the row — a layout concern, not a semantic
one — and the tooltip always carries the value in full.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy

from dicomviewer.core.header import header_summary
from dicomviewer.ui.plain_text import plain_label, plain_tooltip
from dicomviewer.ui.theme import HEADER_CAPTION, HEADER_STRIP

MAX_FIELD_LENGTH = 48
#: The field that gives up its width when the row is short (SRS-069). The
#: others identify the patient and the study and are never cut to fit.
ELIDED_FIELD = "SOP class"
#: Pixels between a caption and its value, and between one pair and the next.
CAPTION_GAP = 6
PAIR_GAP = 16
#: The narrowest the elided field gets, in pixels.
ELIDED_MIN_WIDTH = 40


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
        # A caption sits close to its value and the pairs stand apart; the
        # tighter inner gap also keeps every pair whole at the window's
        # minimum width.
        layout.setSpacing(0)

        self._cells: list[tuple[QLabel, QLabel]] = []
        for field in header_summary(None):
            caption = QLabel(f"{field.label}:")
            caption.setObjectName(HEADER_CAPTION)
            value = _ElidingLabel() if field.label == ELIDED_FIELD else plain_label()
            if self._cells:
                layout.addSpacing(PAIR_GAP)
            layout.addWidget(caption)
            layout.addSpacing(CAPTION_GAP)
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


class _ElidingLabel(QLabel):
    """A plain-text label that cuts its text with an ellipsis to fit its width.

    It asks for its whole text but will take as little as
    ``ELIDED_MIN_WIDTH``, so when the row is short this label shrinks and the
    labels beside it keep their full text.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self._full = ""

    def setText(self, text: str):
        self._full = text
        self.updateGeometry()
        self._elide()

    def full_text(self) -> str:
        return self._full

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setWidth(self.fontMetrics().horizontalAdvance(self._full)
                      + self.contentsMargins().left() + self.contentsMargins().right())
        return hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(ELIDED_MIN_WIDTH)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def showEvent(self, event):
        super().showEvent(event)
        self._elide()

    def _elide(self):
        width = self.contentsRect().width()
        text = self._full
        if self.isVisible() and width > 0:
            text = self.fontMetrics().elidedText(
                self._full, Qt.TextElideMode.ElideRight, width)
        super().setText(text)
