"""The header summary strip: whose scan this is, and what made it.

Renders what :mod:`dicomviewer.core.header` extracts. The length cap lives
here rather than in the core module because it exists to stop one long value
squeezing its neighbours out of the row — a layout concern, not a semantic
one — and the tooltip always carries the value in full.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget

from dicomviewer.core.header import header_summary
from dicomviewer.ui.plain_text import plain_label, plain_tooltip
from dicomviewer.ui.theme import HEADER_CAPTION, HEADER_STRIP

MAX_FIELD_LENGTH = 48
#: Pixels between a caption and its value, and between one pair and the next.
CAPTION_GAP = 6
PAIR_GAP = 16
#: When the row cannot hold every field, whole fields are hidden in this
#: order (SRS-069). Patient, ID, Study date and Modality are never hidden or
#: cut: they say whose scan this is, and a silently shortened name or date is
#: worse than a missing model.
DROP_ORDER = ("SOP class", "Model", "Manufacturer", "Laterality")
#: The field that may be shortened with an ellipsis before it is hidden.
ELIDED_FIELD = "SOP class"
#: The fewest characters of it worth showing before the ellipsis.
ELIDED_MIN_CHARS = 4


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
        layout.setSpacing(PAIR_GAP)

        # Each caption and value share a holder, so a field hides whole and
        # the gap beside it goes with it.
        self._cells: list[tuple[QLabel, QLabel]] = []
        self._pairs: dict[str, QWidget] = {}
        for field in header_summary(None):
            caption = QLabel(f"{field.label}:")
            caption.setObjectName(HEADER_CAPTION)
            value = _ElidingLabel() if field.label == ELIDED_FIELD else plain_label()
            pair = QWidget()
            pair_layout = QHBoxLayout(pair)
            pair_layout.setContentsMargins(0, 0, 0, 0)
            pair_layout.setSpacing(CAPTION_GAP)
            pair_layout.addWidget(caption)
            pair_layout.addWidget(value)
            layout.addWidget(pair)
            self._cells.append((caption, value))
            self._pairs[field.label] = pair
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
        self._fit()

    def is_shown(self, label: str) -> bool:
        """Whether the field *label* has room in the row (not hidden by DROP_ORDER)."""
        return not self._pairs[label].isHidden()

    def minimumSizeHint(self):
        # Only the fields that are never dropped bound the strip; the rest
        # make way rather than push the window wider.
        hint = super().minimumSizeHint()
        kept = [label for label in self._pairs if label not in DROP_ORDER]
        margins = self.layout().contentsMargins()
        hint.setWidth(self._needed(kept) + margins.left() + margins.right())
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit()

    def _width(self, label: str, squeezed: bool = False) -> int:
        caption, value = self._cells[list(self._pairs).index(label)]
        width = (value.minimumSizeHint() if squeezed else value.sizeHint()).width()
        return caption.sizeHint().width() + CAPTION_GAP + width

    def _needed(self, labels, squeezed: str = "") -> int:
        if not labels:
            return 0
        return (sum(self._width(label, label == squeezed) for label in labels)
                + PAIR_GAP * (len(labels) - 1))

    def _fit(self):
        """Hide fields in DROP_ORDER until the rest fit at their full width."""
        margins = self.layout().contentsMargins()
        room = self.width() - margins.left() - margins.right()
        shown = list(self._pairs)
        for label in DROP_ORDER:
            if self._needed(shown) <= room:
                break
            if label == ELIDED_FIELD and self._needed(shown, squeezed=label) <= room:
                break
            shown.remove(label)
        for label, pair in self._pairs.items():
            pair.setHidden(label not in shown)


class _ElidingLabel(QLabel):
    """A plain-text label that cuts its text with an ellipsis to fit its width.

    It asks for its whole text but will take as little as its first
    ``ELIDED_MIN_CHARS`` characters and the ellipsis, so when the row is
    short this label shrinks and the labels beside it keep their full text.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self._full = ""

    def setText(self, text: str):
        self._full = text
        self.updateGeometry()
        self._elide()

    def full_text(self) -> str:
        return self._full

    def _text_width(self, text: str) -> int:
        margins = self.contentsMargins()
        return (self.fontMetrics().horizontalAdvance(text)
                + margins.left() + margins.right())

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setWidth(self._text_width(self._full))
        return hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        shortest = self._full
        if len(shortest) > ELIDED_MIN_CHARS + 1:
            shortest = shortest[:ELIDED_MIN_CHARS] + "…"
        hint.setWidth(self._text_width(shortest))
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
        metrics = self.fontMetrics()
        # elidedText works in fractional widths and may cut a text that the
        # integer advance says fits exactly; only cut what does not fit.
        if self.isVisible() and 0 < width < metrics.horizontalAdvance(text):
            text = metrics.elidedText(
                self._full, Qt.TextElideMode.ElideRight, width)
        super().setText(text)


def _truncated(text: str) -> str:
    if len(text) > MAX_FIELD_LENGTH:
        return text[:MAX_FIELD_LENGTH] + "…"
    return text

