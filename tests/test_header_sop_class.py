"""SRS-069 — SOP class in the header strip (Unit / Widget).

The strip names what kind of object the file is, by its registered name,
with the UID in the tooltip.

TC-SOP-01 .. TC-SOP-06.
"""

from __future__ import annotations

import pytest
from pydicom.tag import Tag

from dicomviewer.core.header import ABSENT, EMPTY, UNREADABLE, header_summary
from dicomviewer.ui.header_strip import MAX_FIELD_LENGTH, HeaderSummaryStrip
from factory import ds_bad_element, ds_min

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

PDF_STORAGE = "1.2.840.10008.5.1.4.1.1.104.1"
MF_TRUE_COLOUR_SC = "1.2.840.10008.5.1.4.1.1.7.4"


def _field(ds):
    return next(f for f in header_summary(ds) if f.label == "SOP class")


def _cell(qtbot, ds):
    """The SOP class cell; the strip stays owned by qtbot so it outlives us."""
    strip = HeaderSummaryStrip()
    qtbot.addWidget(strip)
    strip.load_dataset(ds)
    labels = [f.label for f in header_summary(None)]
    return strip, strip._cells[labels.index("SOP class")]


# ── TC-SOP-01 ────────────────────────────────────────────────────────────────

def test_TC_SOP_01_sop_class_follows_modality():
    """AC-069-1 — SOP class sits right after Modality."""
    labels = [f.label for f in header_summary(None)]
    assert labels[labels.index("Modality") + 1] == "SOP class"


# ── TC-SOP-02 ────────────────────────────────────────────────────────────────

def test_TC_SOP_02_registered_uid_shown_by_name():
    """AC-069-2 — the registered name, not the dotted UID."""
    ds = ds_min()
    ds.SOPClassUID = PDF_STORAGE
    field = _field(ds)
    assert field.value == "Encapsulated PDF Storage"
    assert field.stored == PDF_STORAGE


# ── TC-SOP-03 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("uid", ["1.2.3.4.5.6.7", "1.2.392.200036.9116.7.8.1"])
def test_TC_SOP_03_unregistered_uid_shown_as_stored(uid):
    """AC-069-3 — an unregistered or private UID is shown as stored."""
    ds = ds_min()
    ds.SOPClassUID = uid
    field = _field(ds)
    assert field.value == uid
    assert field.stored == ""


# ── TC-SOP-04 ────────────────────────────────────────────────────────────────

def test_TC_SOP_04_tooltip_names_the_tag_and_the_full_uid(qtbot):
    """AC-069-4 — the tooltip carries (0008,0016), the name and the UID."""
    ds = ds_min()
    ds.SOPClassUID = PDF_STORAGE
    _strip, (caption, value) = _cell(qtbot, ds)
    for tooltip in (caption.toolTip(), value.toolTip()):
        assert "SOPClassUID (0008,0016)" in tooltip
        assert "Encapsulated PDF Storage" in tooltip
        assert PDF_STORAGE in tooltip


# ── TC-SOP-05 ────────────────────────────────────────────────────────────────

def test_TC_SOP_05_long_name_truncated_with_full_name_in_tooltip(qtbot):
    """AC-069-5 — a name past the cap is cut; the tooltip has it whole."""
    ds = ds_min()
    ds.SOPClassUID = MF_TRUE_COLOUR_SC
    name = "Multi-frame True Color Secondary Capture Image Storage"
    assert len(name) > MAX_FIELD_LENGTH
    _strip, (_, value) = _cell(qtbot, ds)
    assert value.text() == name[:MAX_FIELD_LENGTH] + "…"
    assert name in value.toolTip()
    assert MF_TRUE_COLOUR_SC in value.toolTip()


# ── TC-SOP-06 ────────────────────────────────────────────────────────────────

def test_TC_SOP_06_absent_empty_and_unreadable_apply_unchanged():
    """AC-069-6 — the SRS-040 outcomes hold for SOP class too."""
    ds = ds_min()
    del ds.SOPClassUID
    assert _field(ds).value == ABSENT

    ds.SOPClassUID = ""
    assert _field(ds).value == EMPTY

    # The SOP class element re-pointed at a value that raises on access,
    # as TC-HDR-06 does for Manufacturer.
    bad = ds_bad_element("comma_ds")
    raw = bad._dict[Tag(0x0028, 0x1051)]
    bad._dict[Tag(0x0008, 0x0016)] = raw.__class__(
        Tag(0x0008, 0x0016), "DS", 4, b"1,5 ", 0, True, True)
    assert _field(bad).value == UNREADABLE
