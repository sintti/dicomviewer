"""Q8 — the PyInstaller spec's hand-maintained dependency assumptions (Unit).

``dicomviewer.spec`` names hidden imports that ``collect_all()`` does not find
by itself. Those names were written against pydicom 2.x and went stale without
failing anything: PyInstaller reports an unresolvable hidden import as a log
line and completes the build regardless, so the rot was only visible to whoever
read the build output.

These cases make the list self-checking against the installed dependency
versions. They assert the spec's *contents*, not a build — producing a bundle
needs a build machine, and CI's installer workflow does that (Q9, TC-E2E-09).

TC-SPEC-01 .. TC-SPEC-03.
"""

from __future__ import annotations

import importlib

import pytest

from packaging_meta import spec_hidden_imports

# Names removed from, or deprecated out of, pydicom 3. Neither resolves today:
# the package is a shim scheduled for removal in v4.0 and the submodule is gone.
PYDICOM_2X_ENCODER_NAMES = {"pydicom.encoders", "pydicom.encoders.native"}


# ── TC-SPEC-01 ───────────────────────────────────────────────────────────────

def test_TC_SPEC_01_spec_lists_hidden_imports():
    """The literal list is found and is not silently empty.

    Guards the parse itself: were ``all_hidden`` restructured so the literal no
    longer parsed out, TC-SPEC-02 would pass vacuously.
    """
    names = spec_hidden_imports()
    assert names, "no literal hidden imports parsed out of dicomviewer.spec"
    assert all(isinstance(n, str) and n for n in names)


# ── TC-SPEC-02 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", spec_hidden_imports())
def test_TC_SPEC_02_every_hand_listed_hidden_import_resolves(name):
    """Every hand-maintained hidden import is importable here.

    A name that a dependency release removes fails this case instead of
    degrading to a "Hidden import not found" line nobody reads. An entry that is
    legitimately optional — present on one platform only, say — does not belong
    in the literal list unguarded; give it the conditional the build needs.
    """
    try:
        importlib.import_module(name)
    except ImportError as exc:  # pragma: no cover - the failure message is the point
        pytest.fail(
            f"dicomviewer.spec lists hidden import {name!r}, which does not "
            f"resolve against the installed dependencies: {exc}"
        )


# ── TC-SPEC-03 ───────────────────────────────────────────────────────────────

def test_TC_SPEC_03_pydicom_2x_encoder_names_are_gone():
    """The two pydicom 2.x encoder entries stay out of the spec.

    TC-SPEC-02 already fails on ``pydicom.encoders.native``, but
    ``pydicom.encoders`` still imports as a deprecation shim, so it would pass
    there while remaining wrong to ship. This names both explicitly.
    """
    listed = set(spec_hidden_imports())
    assert not (listed & PYDICOM_2X_ENCODER_NAMES), (
        "dicomviewer.spec still lists pydicom 2.x encoder modules: "
        f"{sorted(listed & PYDICOM_2X_ENCODER_NAMES)}. The pydicom 3 "
        "replacements are pydicom.pixels.encoders[.native]."
    )
