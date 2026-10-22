"""What a release build is made from: locked versions and the licences it ships.

Audit P1 item 10: installer builds took whatever versions were newest, so two
builds of one commit could bundle different libraries. They now install the
runtime dependencies from a hashed lock first. And since the application moved
to permissively licensed and LGPL dependencies, every bundle carries the
notices of what it contains.

TC-REL-01 .. TC-REL-05.
"""

from __future__ import annotations

import re
import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
LOCK = REPO_ROOT / "requirements-lock.txt"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "build-installers.yml"


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _runtime_names() -> set[str]:
    names = set()
    for line in (REPO_ROOT / "requirements.txt").read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            names.add(_normalise(re.match(r"[A-Za-z0-9._-]+", line).group(0)))
    return names


def _locked() -> dict[str, list[str]]:
    """Locked distribution -> its hashes."""
    entries: dict[str, list[str]] = {}
    current = None
    for line in LOCK.read_text().splitlines():
        if re.match(r"^[A-Za-z0-9]", line):
            current = _normalise(line.split("==", 1)[0])
            assert "==" in line, f"not pinned exactly: {line}"
            entries[current] = []
        elif "--hash=sha256:" in line and current:
            entries[current].append(line.strip())
    return entries


# ── TC-REL-01 ────────────────────────────────────────────────────────────────

def test_TC_REL_01_every_runtime_dependency_is_locked_with_hashes():
    locked = _locked()
    assert _runtime_names() <= set(locked)
    assert all(hashes for hashes in locked.values())


# ── TC-REL-02 ────────────────────────────────────────────────────────────────

def test_TC_REL_02_both_installer_builds_install_the_lock_first():
    text = WORKFLOW.read_text()
    lock_step = "pip install --require-hashes --no-deps -r requirements-lock.txt"
    for platform in ("windows", "mac"):
        build_step = f"pip install -r requirements-{platform}.txt"
        assert text.index(lock_step) < text.index(build_step)
    assert text.count(lock_step) == 2
    for tools in ("requirements-windows.txt", "requirements-mac.txt"):
        pins = [l for l in (REPO_ROOT / tools).read_text().splitlines()
                if l and not l.startswith(("#", "-"))]
        assert pins and all("==" in pin or pin.startswith("setuptools") for pin in pins)


# ── TC-REL-03 ────────────────────────────────────────────────────────────────

def test_TC_REL_03_the_notices_cover_every_bundled_library(tmp_path):
    notices = runpy.run_path(str(REPO_ROOT / "packaging" / "third_party_notices.py"))
    text = notices["write_notices"](tmp_path / "N.txt").read_text()
    headings = {_normalise(m.group(1)) for m in
                re.finditer(r"^([A-Za-z0-9_.-]+) \d", text, re.M)}
    assert _runtime_names() - {"pyside6-essentials"} <= headings
    assert "pyside6-essentials" in headings and "shiboken6" in headings
    # PySide6 ships no licence file, so its LGPL statement and texts are added.
    assert "you may replace them with your own" in text
    assert text.count("GNU LESSER GENERAL PUBLIC LICENSE") == 1
    assert "GNU GENERAL PUBLIC LICENSE" in text
    # Each package's own licence file is reproduced, not only named.
    assert "--- pydicom-" in text and "--- numpy-" in text
    # The application's own notice comes first.
    assert text.startswith((REPO_ROOT / "NOTICE").read_text().rstrip())


# ── TC-REL-04 ────────────────────────────────────────────────────────────────

def test_TC_REL_04_both_bundles_carry_the_notices():
    spec = (REPO_ROOT / "dicomviewer.spec").read_text()
    assert "third_party_notices.py" in spec and "(str(_notices), \".\")" in spec
    setup = (REPO_ROOT / "setup.py").read_text()
    assert "third_party_notices.py" in setup and 'if "py2app" in sys.argv' in setup
    # And the application's own licence and notice, which Apache-2.0 asks
    # every copy to carry.
    assert '("LICENSE", "."), ("NOTICE", ".")' in spec
    assert 'DATA_FILES = ["icon.svg", "LICENSE", "NOTICE"]' in setup
    assert "Apache License" in (REPO_ROOT / "LICENSE").read_text()
    assert "Erkka Karjalainen" in (REPO_ROOT / "NOTICE").read_text()


# ── TC-REL-05 ────────────────────────────────────────────────────────────────

def test_TC_REL_05_no_gpl_only_or_agpl_library_is_a_dependency():
    """The application is to be released under a permissive licence: nothing
    it bundles may be AGPL, or GPL without an LGPL option."""
    locked = set(_locked())
    assert not locked & {"pymupdf", "pymupdfb", "pyqt6", "pyqt6-qt6", "pyqt6-sip"}
    from importlib import metadata
    for name in locked:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        expression = dist.metadata.get("License-Expression") or ""
        if "GPL" in expression:
            assert "LGPL" in expression, f"{name}: {expression}"
        assert "AGPL" not in expression, f"{name}: {expression}"
