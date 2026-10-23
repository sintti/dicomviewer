"""Show text from a file as text, never as markup.

Qt guesses the format of label and tooltip text: a string whose first line
looks like an HTML tag is rendered as rich text. Patient names, descriptions,
paths and error messages all come from the file or the filesystem, so a name
such as ``<b>Doe</b>^John`` would otherwise display bold, and a crafted value
could make the screen show something other than what the file holds. Every
widget that displays such text goes through one of these helpers.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import Qt as GuiQt   # where mightBeRichText and convertFromPlainText live
from PySide6.QtWidgets import QLabel


def plain_label(text: str = "", parent=None) -> QLabel:
    """A QLabel that always renders *text* literally."""
    label = QLabel(parent)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(text)
    return label


def plain_tooltip(text: str) -> str:
    """*text* as a tooltip that displays literally.

    Tooltips have no format setting, so text Qt would take for markup is
    escaped into equivalent HTML. Anything else is returned unchanged, keeping
    the plain-text tooltip's layout.
    """
    if might_be_rich_text(text):
        return GuiQt.convertFromPlainText(text, Qt.WhiteSpaceMode.WhiteSpacePre)
    return text


def might_be_rich_text(text: str) -> bool:
    """Whether Qt would take *text* for markup, as a label or tooltip does."""
    return GuiQt.mightBeRichText(text)


class ElidedLabel(QLabel):
    """A plain-text label that gives way when its row is short of room: its
    text is cut in the middle, with "…", and the whole of it is the tooltip.
    :meth:`text` is the whole text. A *keep* tail given with the text is
    never cut while there is room for it: only the text before it gives way."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self._full = ""
        self._keep = ""
        self.setText(text)

    def setText(self, text: str, keep: str = ""):
        self._full = text
        self._keep = keep if keep and text.endswith(keep) else ""
        self.setToolTip(plain_tooltip(text) if text else "")
        self._elide()
        self.updateGeometry()

    def text(self) -> str:
        return self._full

    def sizeHint(self) -> QSize:
        margins = self.contentsMargins()
        width = self.fontMetrics().horizontalAdvance(self._full) + margins.left() + margins.right()
        return QSize(width, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        metrics, width = self.fontMetrics(), max(0, self.contentsRect().width())
        keep, full = self._keep, self._full
        room = width - metrics.horizontalAdvance(keep)
        if not keep or metrics.horizontalAdvance(full) <= width:
            shown = metrics.elidedText(full, Qt.TextElideMode.ElideMiddle, width)
        elif room > metrics.horizontalAdvance("…"):
            head = full[:len(full) - len(keep)]
            shown = metrics.elidedText(head, Qt.TextElideMode.ElideMiddle, room) + keep
        else:
            # Not even the tail fits: it is shown alone, from its start.
            shown = metrics.elidedText(keep.strip(" |"), Qt.TextElideMode.ElideRight, width)
        super().setText(shown)
