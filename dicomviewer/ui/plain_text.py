"""Show text from a file as text, never as markup.

Qt guesses the format of label and tooltip text: a string whose first line
looks like an HTML tag is rendered as rich text. Patient names, descriptions,
paths and error messages all come from the file or the filesystem, so a name
such as ``<b>Doe</b>^John`` would otherwise display bold, and a crafted value
could make the screen show something other than what the file holds. Every
widget that displays such text goes through one of these helpers.
"""

from __future__ import annotations

from PyQt6 import QtGui  # noqa: F401  (adds convertFromPlainText to Qt)
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel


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
    if Qt.mightBeRichText(text):
        return Qt.convertFromPlainText(text, Qt.WhiteSpaceMode.WhiteSpacePre)
    return text
