"""SRS-040 — header summary strip (Unit / Widget / Integration).

Covers the pure extraction in ``dicomviewer.core.header``, the widget that
renders it, and the two window paths that refresh it.

TC-HDR-01 .. TC-HDR-15.
"""

from __future__ import annotations

import pytest
from pydicom.dataelem import DataElement
from pydicom.tag import Tag
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui.plain_text import might_be_rich_text
from dicomviewer.core.header import (
    ABSENT, EMPTY, UNREADABLE, SummaryField, header_summary,
)
from dicomviewer.ui.header_strip import MAX_FIELD_LENGTH, HeaderSummaryStrip
from factory import ds_bad_element, ds_min

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

EXPECTED_LABELS = ["Patient", "ID", "Study date", "Modality", "SOP class",
                   "Laterality", "Manufacturer", "Model"]


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _strip(qtbot):
    w = HeaderSummaryStrip()
    qtbot.addWidget(w)
    return w


def _by_label(ds) -> dict[str, str]:
    return {f.label: f.value for f in header_summary(ds)}


def _shown(strip: HeaderSummaryStrip) -> dict[str, str]:
    return {caption.text().rstrip(":"): value.text()
            for caption, value in strip._cells}


def _force(ds, tag, vr, valid, text):
    """Install an element holding *text*, bypassing pydicom's validation.

    The suite pins ``reading_validation_mode`` to RAISE (conftest), so a
    non-conformant value cannot be assigned through the normal setter — but a
    file on disk can certainly carry one, which is the case under test.
    """
    elem = DataElement(tag, vr, valid)
    elem._value = text
    ds._dict[Tag(tag)] = elem
    return ds


# ── TC-HDR-01 ────────────────────────────────────────────────────────────────

def test_TC_HDR_01_eight_fields_in_fixed_order():
    """AC-040-1 — the field set and its order are fixed."""
    assert [f.label for f in header_summary(ds_min())] == EXPECTED_LABELS


# ── TC-HDR-02 ────────────────────────────────────────────────────────────────

def test_TC_HDR_02_every_field_present_for_a_sparse_dataset():
    """AC-040-1 — a dataset carrying almost nothing still yields all eight."""
    ds = ds_min()
    fields = header_summary(ds)
    assert len(fields) == len(EXPECTED_LABELS)
    assert all(isinstance(f, SummaryField) and f.value for f in fields)


# ── TC-HDR-03 ────────────────────────────────────────────────────────────────

def test_TC_HDR_03_values_come_from_the_named_elements():
    """AC-040-2 — each field reads its specified element."""
    ds = ds_min()
    ds.PatientName = "Doe^John"
    ds.PatientID = "SYN-042"
    ds.StudyDate = "20260101"
    ds.Modality = "OPT"
    ds.Manufacturer = "Topcon"
    ds.ManufacturerModelName = "3D OCT-2000"
    ds.ImageLaterality = "R"

    assert _by_label(ds) == {
        "Patient": "Doe^John",
        "ID": "SYN-042",
        "Study date": "2026-01-01",
        "Modality": "OPT",
        "SOP class": "Secondary Capture Image Storage",
        "Laterality": "R",
        "Manufacturer": "Topcon",
        "Model": "3D OCT-2000",
    }


# ── TC-HDR-04 ────────────────────────────────────────────────────────────────

def test_TC_HDR_04_absent_element_reads_as_a_dash():
    """AC-040-3 — an element the dataset does not carry renders as ABSENT."""
    ds = ds_min()
    assert "Manufacturer" not in ds
    assert _by_label(ds)["Manufacturer"] == ABSENT


# ── TC-HDR-05 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("stored", ["", "   "])
def test_TC_HDR_05_present_but_empty_element_is_distinguished(stored):
    """AC-040-3 — a zero-length or blank value is not the same as absent."""
    ds = ds_min()
    ds.Manufacturer = stored
    assert _by_label(ds)["Manufacturer"] == EMPTY


# ── TC-HDR-06 ────────────────────────────────────────────────────────────────

def test_TC_HDR_06_undecodable_element_does_not_cost_the_other_fields():
    """AC-040-3 — the SRS-013 contract, applied to the strip."""
    ds = ds_bad_element("comma_ds")
    ds.PatientName = "Doe^John"
    # Re-point a summarised field at the element that raises on access.
    raw = ds._dict[Tag(0x0028, 0x1051)]
    ds._dict[Tag(0x0008, 0x0070)] = raw.__class__(
        Tag(0x0008, 0x0070), "DS", 4, b"1,5 ", 0, True, True)

    summary = _by_label(ds)
    assert summary["Manufacturer"] == UNREADABLE
    assert summary["Patient"] == "Doe^John"
    assert summary["ID"] == "SYN-001"


# ── TC-HDR-07 ────────────────────────────────────────────────────────────────

def test_TC_HDR_07_image_laterality_preferred_over_laterality():
    """AC-040-4 — the per-image element wins when it carries a value."""
    ds = ds_min()
    ds.Laterality = "L"
    ds.ImageLaterality = "R"
    assert _by_label(ds)["Laterality"] == "R"


# ── TC-HDR-08 ────────────────────────────────────────────────────────────────

def test_TC_HDR_08_laterality_falls_back_when_image_laterality_empty():
    """AC-040-4 — an empty preferred element does not mask the fallback."""
    ds = ds_min()
    ds.ImageLaterality = ""
    ds.Laterality = "L"
    assert _by_label(ds)["Laterality"] == "L"


# ── TC-HDR-09 ────────────────────────────────────────────────────────────────

def test_TC_HDR_09_laterality_empty_only_when_every_candidate_is():
    """AC-040-4 — EMPTY is reserved for "present everywhere, valued nowhere"."""
    ds = ds_min()
    ds.ImageLaterality = ""
    ds.Laterality = ""
    assert _by_label(ds)["Laterality"] == EMPTY

    bare = ds_min()
    assert _by_label(bare)["Laterality"] == ABSENT


# ── TC-HDR-10 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("stored,shown", [
    ("20260101", "2026-01-01"),
    ("2026", "2026"),               # non-conformant, shown as stored
    ("not-a-date", "not-a-date"),
])
def test_TC_HDR_10_study_date_formatting(stored, shown):
    """AC-040-5 — eight digits become ISO; anything else is left alone."""
    ds = _force(ds_min(), 0x00080020, "DA", "20260101", stored)
    assert _by_label(ds)["Study date"] == shown


# ── TC-HDR-11 ────────────────────────────────────────────────────────────────

def test_TC_HDR_11_trailing_name_components_are_dropped():
    """AC-040-6 — PN padding is not shown as empty name components."""
    ds = ds_min()
    ds.PatientName = "Doe^John^^^"
    assert _by_label(ds)["Patient"] == "Doe^John"


# ── TC-HDR-12 ────────────────────────────────────────────────────────────────

def test_TC_HDR_12_long_value_truncated_with_full_text_in_tooltip(qtbot):
    """AC-040-7 — the row is protected; the value is not lost."""
    # Long enough to truncate, short enough to stay within LO's 64 characters.
    long_model = "M" * (MAX_FIELD_LENGTH + 10)
    ds = ds_min()
    ds.ManufacturerModelName = long_model

    strip = _strip(qtbot)
    strip.load_dataset(ds)

    caption, value = strip._cells[EXPECTED_LABELS.index("Model")]
    assert value.text() == "M" * MAX_FIELD_LENGTH + "…"
    assert long_model in value.toolTip()
    assert "ManufacturerModelName (0008,1090)" in caption.toolTip()


# ── TC-HDR-13 ────────────────────────────────────────────────────────────────

def test_TC_HDR_13_strip_is_empty_before_a_file_is_opened(qtbot):
    """AC-040-8 — a freshly built window shows the fields, all absent."""
    app = _app(qtbot)
    shown = _shown(app.header_strip)
    assert list(shown) == EXPECTED_LABELS
    assert set(shown.values()) == {ABSENT}


# ── TC-HDR-14 ────────────────────────────────────────────────────────────────

def test_TC_HDR_14_strip_refreshed_on_load_and_on_edit(qtbot, tmp_path):
    """AC-040-9 — loading populates it; an edit keeps it honest."""
    ds = ds_min()
    ds.PatientName = "Doe^John"
    path = tmp_path / "a.dcm"
    ds.save_as(str(path), enforce_file_format=False)

    app = _app(qtbot)
    app.load_file(str(path))
    assert _shown(app.header_strip)["Patient"] == "Doe^John"

    app._dataset.PatientName = "Anonymous^Patient"
    app._mark_modified()
    assert _shown(app.header_strip)["Patient"] == "Anonymous^Patient"


# ── TC-HDR-15 ────────────────────────────────────────────────────────────────

def test_TC_HDR_15_markup_in_a_value_is_shown_as_text(qtbot):
    """AC-040-10 — a name that looks like HTML is displayed as stored."""
    name = "<b>Doe</b>^John"
    ds = ds_min()
    _force(ds, 0x00100010, "PN", "", name)

    strip = _strip(qtbot)
    strip.load_dataset(ds)

    caption, value = strip._cells[EXPECTED_LABELS.index("Patient")]
    assert value.textFormat() == Qt.TextFormat.PlainText
    assert value.text() == name
    for tooltip in (caption.toolTip(), value.toolTip()):
        doc = QTextDocument()
        if might_be_rich_text(tooltip):
            doc.setHtml(tooltip)
        else:
            doc.setPlainText(tooltip)
        assert name in doc.toPlainText()
