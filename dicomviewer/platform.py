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
    """Resolve a bundled resource path for dev runs and both frozen builds.

    The three layouts put resources in three different places, and only one of
    them can be derived from this file's own location:

    * **PyInstaller** unpacks them next to ``sys._MEIPASS``.
    * **py2app** never sets ``_MEIPASS``. It puts ``data_files`` in the bundle's
      ``Contents/Resources`` but the application package under
      ``Contents/Resources/lib/python3.X/``, so walking up from ``__file__``
      lands two directories short. py2app exports ``RESOURCEPATH`` for exactly
      this reason.
    * **A dev run** has them at the repo root, the parent of this package.

    Candidates are tried in that order and the first that exists wins, so a
    layout that does not apply simply falls through.
    """
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)        # PyInstaller
    if meipass:
        candidates.append(str(meipass))
    resources = os.environ.get("RESOURCEPATH")      # py2app
    if resources:
        candidates.append(resources)
    candidates.append(str(Path(__file__).resolve().parent.parent))   # dev run

    for base in candidates:
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    # Nothing found: still return a definite path, from the most specific base,
    # so the caller reports a location rather than an empty string.
    return os.path.join(candidates[0], name)
