"""Resource resolution across the dev run and both frozen layouts.

``_resource_path`` is the only code whose correct branch depends on how the
application was packaged, and none of its frozen branches can run under pytest.
These cases drive the branches directly by simulating each layout in a tmp_path,
so a packaging regression is caught from source.

TC-RES-01 .. TC-RES-05.
"""

from __future__ import annotations

import os

import pytest

from dicomviewer.platform import _resource_path

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _layout(root, name="icon.svg"):
    """Create *name* under *root* and return its path."""
    root.mkdir(parents=True, exist_ok=True)
    f = root / name
    f.write_text("<svg/>", encoding="utf-8")
    return str(f)


# ── TC-RES-01 ────────────────────────────────────────────────────────────────

def test_TC_RES_01_dev_run_resolves_from_repo_root(monkeypatch):
    """A plain source run finds resources at the repo root, not in the package."""
    monkeypatch.delenv("RESOURCEPATH", raising=False)
    monkeypatch.delattr("sys._MEIPASS", raising=False)
    assert _resource_path("icon.svg") == os.path.join(REPO_ROOT, "icon.svg")
    assert os.path.isfile(_resource_path("icon.svg"))


# ── TC-RES-02 ────────────────────────────────────────────────────────────────

def test_TC_RES_02_pyinstaller_resolves_from_meipass(monkeypatch, tmp_path):
    """A PyInstaller build resolves against sys._MEIPASS."""
    import sys
    expected = _layout(tmp_path / "meipass")
    monkeypatch.delenv("RESOURCEPATH", raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "meipass"), raising=False)
    assert _resource_path("icon.svg") == expected


# ── TC-RES-03 ────────────────────────────────────────────────────────────────

def test_TC_RES_03_py2app_resolves_from_resourcepath(monkeypatch, tmp_path):
    """A py2app bundle resolves against RESOURCEPATH.

    py2app never sets _MEIPASS and places the application package two levels
    below Contents/Resources, so deriving the base from the package's own
    location would miss the resource entirely.
    """
    import sys
    resources = tmp_path / "Contents" / "Resources"
    expected = _layout(resources)
    # The package would live here; note it is *not* the resource directory.
    (resources / "lib" / "python3.99" / "dicomviewer").mkdir(parents=True)
    monkeypatch.delattr("sys._MEIPASS", raising=False)
    monkeypatch.setenv("RESOURCEPATH", str(resources))
    assert _resource_path("icon.svg") == expected


# ── TC-RES-04 ────────────────────────────────────────────────────────────────

def test_TC_RES_04_meipass_wins_over_resourcepath(monkeypatch, tmp_path):
    """When both are set the PyInstaller base is preferred."""
    import sys
    expected = _layout(tmp_path / "meipass")
    _layout(tmp_path / "resources")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "meipass"), raising=False)
    monkeypatch.setenv("RESOURCEPATH", str(tmp_path / "resources"))
    assert _resource_path("icon.svg") == expected


# ── TC-RES-05 ────────────────────────────────────────────────────────────────

def test_TC_RES_05_missing_resource_returns_a_definite_path(monkeypatch, tmp_path):
    """An absent resource still yields a path naming the most specific base."""
    import sys
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.delenv("RESOURCEPATH", raising=False)
    got = _resource_path("does-not-exist.svg")
    assert got == os.path.join(str(tmp_path), "does-not-exist.svg")
    assert not os.path.exists(got)
