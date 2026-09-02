"""Platform-specific presentation helpers: fonts, key notation, bundled files."""

import os
import sys
from pathlib import Path

from PyQt6.QtGui import QFont, QFontDatabase, QKeySequence


def _monospace_font(point_size: int) -> QFont:
    """The platform's own fixed-pitch UI face at the given size.

    A specific macOS face was hardcoded here, which resolves to a proportional
    fallback on other platforms and misaligns every tag-value column.
    """
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    # Also state the intent on the request itself, so the substitution Qt picks
    # when the exact system face is unavailable is still a monospaced one.
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFixedPitch(True)
    font.setPointSize(point_size)
    return font


def _key_hint(sequence) -> str:
    """Render a shortcut in the platform's own key notation, e.g. " (Ctrl+O)"."""
    text = QKeySequence(sequence).toString(QKeySequence.SequenceFormat.NativeText)
    return f" ({text})" if text else ""


def _resource_path(name: str) -> str:
    """Resolve a bundled resource path for dev runs and frozen builds.

    Frozen builds unpack resources next to ``sys._MEIPASS``; in a dev run the
    resources sit at the repo root, which is the *parent* of this package.
    """
    base = getattr(sys, "_MEIPASS", None) or str(Path(__file__).resolve().parent.parent)
    return os.path.join(base, name)
