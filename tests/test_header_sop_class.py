"""SRS-069 — SOP class in the header strip (Unit / Widget).

The strip names what kind of object the file is, by its registered name,
with the UID in the tooltip.

TC-SOP-01 .. TC-SOP-09.
"""

from __future__ import annotations

import pytest
from pydicom.tag import Tag

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.header import ABSENT, EMPTY, UNREADABLE, header_summary
from dicomviewer.ui.header_strip import (
    DROP_ORDER, MAX_FIELD_LENGTH, HeaderSummaryStrip,
)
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


# ── TC-SOP-07 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("uid", ["1.2.840.10008.1.2.1", "1.2.840.10008.1.2.4.50"])
def test_TC_SOP_07_a_uid_that_is_not_a_sop_class_is_shown_as_stored(uid):
    """AC-069-3 — a transfer syntax or other registered UID is not named."""
    ds = ds_min()
    ds.SOPClassUID = uid
    field = _field(ds)
    assert field.value == uid
    assert field.stored == ""


# ── TC-SOP-08 ────────────────────────────────────────────────────────────────

LONG_NAME = "Virtanen-Korhonen^Matti Juhani"
ALWAYS = ("Patient", "ID", "Study date", "Modality")


def _realistic(uid=MF_TRUE_COLOUR_SC):
    ds = ds_min()
    ds.PatientName = LONG_NAME
    ds.PatientID = "SYN-042"
    ds.StudyDate = "20240305"
    ds.Modality = "OPT"
    ds.ImageLaterality = "R"
    ds.Manufacturer = "TOPCON"
    ds.ManufacturerModelName = "Maestro2"
    ds.SOPClassUID = uid
    return ds


def _shown_app(qtbot, ds, width, explorer):
    app = DicomViewerApp()
    qtbot.addWidget(app)
    app.set_explorer_shown(explorer)
    app.header_strip.load_dataset(ds)
    app.resize(width, 700)
    app.show()
    qtbot.waitExposed(app)
    return app


def _assert_nothing_clipped(strip, ds):
    """Every field on show has its full text, but for an elided SOP class."""
    by_label = {f.label: f for f in header_summary(ds)}
    for caption, value in strip._cells:
        label = caption.text().rstrip(":")
        if not strip.is_shown(label):
            continue
        for widget in (caption, value):
            assert widget.width() >= widget.fontMetrics().horizontalAdvance(
                widget.text()), label
        if label == "SOP class":
            name = by_label[label].value
            if value.text() != name:
                assert value.text().endswith("…")
                assert name.startswith(value.text()[:-1])
            assert name in value.toolTip()
        else:
            assert value.text() == by_label[label].value, label


@pytest.mark.parametrize("explorer", [False, True], ids=["explorer-closed",
                                                         "explorer-open"])
@pytest.mark.parametrize("uid", [
    "1.2.840.10008.5.1.4.1.1.77.1.5.4",   # Ophthalmic Tomography Image Storage
    MF_TRUE_COLOUR_SC,
])
def test_TC_SOP_08_at_minimum_width_identity_is_never_cut(qtbot, uid, explorer):
    """AC-069-5 — at 1100 px fields are hidden in drop order, never clipped."""
    ds = _realistic(uid)
    app = _shown_app(qtbot, ds, 1100, explorer)
    assert app.width() == 1100
    strip = app.header_strip
    for label in ALWAYS:
        assert strip.is_shown(label), label
    _assert_nothing_clipped(strip, ds)
    # Hidden fields are a suffix of the drop order: none is hidden while one
    # earlier in the order is still shown.
    hidden = [label for label in DROP_ORDER if not strip.is_shown(label)]
    assert hidden == list(DROP_ORDER[:len(hidden)])
    if explorer:
        assert hidden, "an 800 px strip cannot hold all eight fields"


# ── TC-SOP-09 ────────────────────────────────────────────────────────────────

def test_TC_SOP_09_hidden_fields_return_when_the_window_widens(qtbot):
    """AC-069-5 — dropping a field is undone as soon as there is room."""
    ds = _realistic()
    app = _shown_app(qtbot, ds, 1100, explorer=True)
    strip = app.header_strip
    assert not all(strip.is_shown(label) for label in DROP_ORDER)

    app.set_explorer_shown(False)
    app.resize(1600, 700)
    qtbot.waitUntil(lambda: all(strip.is_shown(label) for label in DROP_ORDER))
    capped = "Multi-frame True Color Secondary Capture Image Storage"[
        :MAX_FIELD_LENGTH] + "…"
    qtbot.waitUntil(lambda: strip._cells[4][1].text() == capped)
    _assert_nothing_clipped(strip, ds)
