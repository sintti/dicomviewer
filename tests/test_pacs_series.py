"""SRS-065: a PACS study's series, listed by scan type and opened into the
slots (redesign step 21).

The studies come from ``tests/fake_dicomweb.py`` on localhost; the proxy
variables are cleared so it is reached directly.
"""

from __future__ import annotations

from pathlib import Path

import pydicom
import pytest
from fake_dicomweb import FakeDicomWeb
from test_pacs_open import _add, _app, _no_proxy  # noqa: F401  (a fixture)

from dicomviewer.pacs.query import Series, series_from_json, series_type
from dicomviewer.ui.pacs import STUDY_ROLE

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _described(fake, uid, *described):
    """Give study *uid*'s series these (modality, description) pairs."""
    for number, info in enumerate(described, start=1):
        fake.series_info[f"{uid}.{number}"] = info


def _listed(qtbot, page, uid):
    qtbot.waitUntil(lambda: page.selected is not None and page.selected.uid == uid
                    and bool(page.series), timeout=5000)


def _select(page, uid):
    for item in page.study_items():
        if item.data(0, STUDY_ROLE).uid == uid:
            page.results.setCurrentItem(item)
            return
    raise AssertionError(uid)


# ── TC-PSER-01 ───────────────────────────────────────────────────────────────

def test_TC_PSER_01_series_grouped_by_scan_type():
    """AC-065-1: the scan type is read from the description's words."""
    assert series_type("MR", "t2_tse_tra") == "T2"          # "_" parts words too
    assert series_type("MR", "T2 TSE AX") == "T2"
    assert series_type("MR", "AX T1 MPRAGE") == "T1"        # the first type that matches
    assert series_type("MR", "DWI b1000") == "Diffusion"
    assert series_type("MR", "Localizer") == "Localizer"
    assert series_type("CT", "3 plane loc") == "Localizer"
    assert series_type("CT", "Thorax 1.0 Axial") == "Axial"
    assert series_type("CT", "Coronal MPR") == "Coronal"
    assert series_type("CT", "Body 5.0") == "CT"            # the modality, else Other
    assert series_type("", "") == "Other"
    assert series_type("MR", "Tractography") == "MR"        # "tra" only as a word

    one = series_from_json({"0020000E": {"Value": ["1.2"]}, "00200011": {"Value": [3]},
                            "00080060": {"Value": ["MR"]},
                            "0008103E": {"Value": ["FLAIR"]},
                            "00201209": {"Value": [24]}})
    assert one == Series("1.2", 3, "MR", "FLAIR", 24) and one.kind == "T2"
    assert Series("1.3", 4).label == "Series 4"
    assert series_from_json({"00200011": {"Value": [1]}}) is None


# ── TC-PSER-02 ───────────────────────────────────────────────────────────────

def test_TC_PSER_02_the_details_list_the_series(qtbot):
    """AC-065-1: the selected study's series, by scan type, each with Open."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("MR",), images=(1, 3, 2, 1))
        _described(fake, "1", ("MR", "Localizer"), ("MR", "T2 TSE AX"),
                   ("MR", "FLAIR AX"), ("MR", ""))
        a = _app(qtbot, fake)
        page = a.pacs_page
        _listed(qtbot, page, "1")
        assert page.series_kinds == ["Localizer", "T2", "MR"]
        assert list(page.series_group_buttons) == ["T2"]    # one series: its own Open
        assert page.series_group_buttons["T2"].text() == "Open 2 in grid"
        assert list(page.series_buttons) == ["1.1", "1.2", "1.3", "1.4"]
        assert page.series_buttons["1.2"].accessibleName() == "Open T2 TSE AX"
        assert page.series_buttons["1.4"].accessibleName() == "Open Series 4"
        assert page.open_study_button.text() == "Open in slot A"
        assert page.open_all_button.isEnabled()
        assert page.open_all_button.text() == "Open all series in a grid"
        a.close()


# ── TC-PSER-03 ───────────────────────────────────────────────────────────────

def test_TC_PSER_03_open_one_series_into_the_active_slot(qtbot):
    """AC-065-2: Open on a series fetches only that series, into the active slot."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",), images=(2, 3))
        a = _app(qtbot, fake)
        a.set_slot_layout(2)
        a.activate_slot(a.slots[1])
        a.set_pacs_shown(True)
        page = a.pacs_page
        assert page.open_study_button.text() == "Open in slot B"
        _listed(qtbot, page, "1")
        page.series_buttons["1.2"].click()
        assert not a.pacs_shown
        assert fake.retrieved == ["1.2"]                    # that series only
        assert a.slot_layout == 2 and a.active_slot is a.slots[1]
        path = a.slots[1].document.path
        assert pydicom.dcmread(path).SeriesInstanceUID == "1.2"
        assert Path(path).name == "0002-00001.dcm"
        assert a.slots[0].document.path is None
        a.close()


# ── TC-PSER-04 ───────────────────────────────────────────────────────────────

def test_TC_PSER_04_open_a_group_or_all_into_a_grid(qtbot):
    """AC-065-3: a group, or all series, fill a slot each; one fetched series
    is not fetched again."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("MR",), images=(1, 2, 2))
        _described(fake, "1", ("MR", "Localizer"), ("MR", "T2 AX"), ("MR", "T2 COR"))
        a = _app(qtbot, fake)
        a.set_slot_layout(1)
        page = a.pacs_page
        _listed(qtbot, page, "1")
        page.series_group_buttons["T2"].click()
        assert a.slot_layout == 2 and a.active_slot is a.slots[0]
        assert [pydicom.dcmread(s.document.path).SeriesInstanceUID
                for s in a.slots[:2]] == ["1.2", "1.3"]
        assert fake.retrieved == ["1.2", "1.3"]

        a.set_pacs_shown(True)
        _listed(qtbot, page, "1")
        page.open_all_button.click()
        assert a.slot_layout == 3
        assert [pydicom.dcmread(s.document.path).SeriesInstanceUID
                for s in a.slots[:3]] == ["1.1", "1.2", "1.3"]
        assert fake.retrieved == ["1.2", "1.3", "1.1"]     # only the one not had
        folders = {Path(s.document.path).parent for s in a.slots[:3]}
        assert len(folders) == 1                            # the study's one folder
        a.close()


# ── TC-PSER-05 ───────────────────────────────────────────────────────────────

def test_TC_PSER_05_the_strip_shows_the_series(qtbot):
    """AC-065-4: one preview per series, named after it; Left and Right still
    step through the images; slot badges sit on their series."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("MR",), images=(3, 2))
        _described(fake, "1", ("MR", "T2 AX"), ("MR", "DWI"))
        a = _app(qtbot, fake)
        a.set_slot_layout(1)
        recent = a.settings.value("recent_files", [])
        page = a.pacs_page
        _listed(qtbot, page, "1")
        page.open_all_button.click()
        strip = a.file_strip
        assert [Path(p).name for p in strip.paths] == ["0001-00001.dcm", "0002-00001.dcm"]
        assert [p.accessibleName() for p in strip.previews] == ["T2 AX", "DWI"]
        assert len(a._folder_files) == 5
        assert strip.current_index == 0
        assert [p.letters for p in strip.previews] == [("A",), ("B",)]

        a.activate_slot(a.slots[0])
        a._navigate(1)                                      # the next image
        assert Path(a.document.path).name == "0001-00002.dcm"
        assert strip.current_index == 0                     # still the first series
        assert strip.previews[0].letters == ("A",)
        a._navigate(2)
        assert Path(a.document.path).name == "0002-00001.dcm"
        assert strip.current_index == 1
        assert strip.previews[1].letters == ("A", "B")

        strip.previews[0].click()                           # back to the first series
        assert Path(a.document.path).name == "0001-00001.dcm"
        assert a.settings.value("recent_files", []) == recent     # none listed
        a.close()


# ── TC-PSER-06 ───────────────────────────────────────────────────────────────

def test_TC_PSER_06_a_listing_that_fails_is_said(qtbot):
    """AC-065-5: a series listing that fails says why; Open study still works."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        _add(fake, "2", ("CT",))
        fake.fail_listing["2"] = 503
        a = _app(qtbot, fake)
        page = a.pacs_page
        _listed(qtbot, page, "1")
        _select(page, "2")
        assert page.series == [] and page.series_state.text() == "Loading series…"
        assert not page.open_all_button.isEnabled()
        qtbot.waitUntil(lambda: "Could not list" in page.series_state.text(), timeout=5000)
        assert "503" in page.series_state.text()
        assert page.series_buttons == {}

        _select(page, "1")                                  # and back: listed again
        _listed(qtbot, page, "1")
        assert page.series_state.isHidden()
        a.close()
