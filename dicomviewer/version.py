"""Release identity: the one version string the whole product reports.

Everything that has to name a release -- the About dialog, the command line,
the macOS bundle's Info.plist and the diagnostics block a user pastes into a
bug report -- reads it from here, so a release is cut by editing one line.

Import cost is deliberately stdlib-only. ``setup.py`` reads ``__version__``
out of this file's text while building, and the packaging scripts run before
Qt or pydicom are necessarily importable, so nothing at module level may
touch them. The dependency versions are gathered inside
:func:`build_environment`, which imports lazily and tolerates each import
failing on its own.
"""

from __future__ import annotations

import importlib
import os
import platform
import sys

# The single source of truth. Keep this a plain string literal on one line:
# setup.py parses it textually rather than importing the package.
__version__ = "1.0.0"

APP_NAME = "DICOM Viewer"

#: ``__version__`` split for comparisons, e.g. ``(1, 0, 0)``.
VERSION_INFO: tuple[int, ...] = tuple(int(part) for part in __version__.split("."))


def version_string() -> str:
    """The product's human-readable identity, e.g. ``"DICOM Viewer 1.0.0"``."""
    return f"{APP_NAME} {__version__}"


def packaging_kind() -> str:
    """How this process was packaged: a frozen build, or a source checkout.

    The two freezers are distinguished because they lay a build out
    differently and a bug report that names the wrong one sends the reader to
    the wrong place. PyInstaller unpacks to ``sys._MEIPASS``; py2app sets
    ``sys.frozen`` but not ``_MEIPASS``, and exports ``RESOURCEPATH``.
    """
    if getattr(sys, "_MEIPASS", None):
        return "PyInstaller"
    if getattr(sys, "frozen", False) or os.environ.get("RESOURCEPATH"):
        return "py2app"
    return "source"


def _dependency_version(module_name: str, attribute: str = "__version__") -> str:
    """The installed version of one dependency, or why it could not be read.

    A diagnostics block is worth most when a dependency is missing or broken,
    so a failed import is reported rather than raised.
    """
    try:
        module = importlib.import_module(module_name)
    except Exception:                       # noqa: BLE001 - any import failure
        return "not installed"
    try:
        return str(getattr(module, attribute))
    except Exception:                       # noqa: BLE001
        return "unknown"


def build_environment() -> dict[str, str]:
    """Everything a bug report needs to place a build, as ordered key/value pairs.

    Dependency versions are read one at a time so that one unimportable
    package does not cost the report the others.
    """
    environment = {
        "Application": version_string(),
        "Packaging": packaging_kind(),
        "Python": platform.python_version(),
        "OS": platform.platform(),
    }

    try:
        import PySide6
        from PySide6.QtCore import qVersion
        environment["Qt"] = qVersion()
        environment["PySide6"] = PySide6.__version__
    except Exception:                       # noqa: BLE001
        environment["Qt"] = "not installed"
        environment["PySide6"] = "not installed"

    environment["pydicom"] = _dependency_version("pydicom")
    environment["numpy"] = _dependency_version("numpy")
    environment["pypdfium2"] = _dependency_version("pypdfium2.version", "PYPDFIUM_INFO")
    environment["PDFium"] = _dependency_version("pypdfium2.version", "PDFIUM_INFO")
    return environment


def diagnostics_text() -> str:
    """The build environment as a block of text, ready for the clipboard."""
    return "\n".join(f"{key}: {value}" for key, value in build_environment().items())
