"""Read the packaging metadata the way a build reads it.

``setup.py``'s ``PLIST`` used to be a literal that could be lifted out with
``ast.literal_eval``. It now derives its version from ``dicomviewer.version``,
so the literal parse no longer covers it. Running the module with
``setuptools.setup`` stubbed gives the tests the same dictionary py2app is
handed, without building anything.
"""

from __future__ import annotations

import runpy
from pathlib import Path

import setuptools

REPO_ROOT = Path(__file__).resolve().parent.parent


def setup_kwargs(monkeypatch) -> dict:
    """The keyword arguments ``setup.py`` would pass to ``setuptools.setup``."""
    captured: dict = {}
    monkeypatch.setattr(setuptools, "setup", lambda **kwargs: captured.update(kwargs))
    runpy.run_path(str(REPO_ROOT / "setup.py"), run_name="not_main")
    return captured


def bundle_plist(monkeypatch) -> dict:
    """The macOS ``Info.plist`` dictionary ``setup.py`` builds."""
    return setup_kwargs(monkeypatch)["options"]["py2app"]["plist"]
