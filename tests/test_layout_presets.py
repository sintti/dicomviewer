"""SRS-067: layout presets, saved from the slots and applied to a study
(redesign step 23).

Local studies are written to a temporary folder; PACS studies come from
``tests/fake_dicomweb.py`` on localhost.
"""

from __future__ import annotations

from pathlib import Path

import pydicom
import pytest
from factory import ds_monochrome2
from fake_dicomweb import FakeDicomWeb
from test_pacs_open import _add, _app, _no_proxy  # noqa: F401  (a fixture)

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.presets import (
    PRESETS_SETTING,
    LayoutPreset,
    match,
    presets_from_json,
    presets_to_json,
    study_series,
)
from dicomviewer.pacs.query import Series

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

#: (series number, modality, description, images) of a sample brain MR.
BRAIN = ((1, "MR", "Localizer", 1), (2, "MR", "T2 TSE AX", 3), (3, "MR", "DWI b1000", 2),
         (4, "MR", "AX T1 MPRAGE", 2))


def _study(folder: Path, study_uid: str, series=BRAIN) -> dict[int, list[str]]:
    """Write a study into *folder*; return each series' files by number."""
    folder.mkdir(exist_ok=True)
    files: dict[int, list[str]] = {}
    for number, modality, description, images in series:
        for instance in range(images, 0, -1):          # written out of order
            ds = ds_monochrome2()
            ds.StudyInstanceUID = study_uid
            ds.SeriesInstanceUID = f"{study_uid}.{number}"
            ds.SeriesNumber, ds.InstanceNumber = number, instance
            ds.Modality, ds.SeriesDescription = modality, description
            path = folder / f"{study_uid}-s{number}-i{instance}.dcm"
            ds.save_as(path, enforce_file_format=True)
            files.setdefault(number, []).insert(0, str(path))
    return files


def _window(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _uid(slot):
    return str(slot.document.dataset.SeriesInstanceUID) if slot.document.dataset else None


# ── TC-PRESET-01 ─────────────────────────────────────────────────────────────

def test_TC_PRESET_01_matching_and_storing():
    """AC-067-2: each slot gets the first series of its type, by number, not
    taken; a slot left empty, or a type the study lacks, gets none."""
    series = [Series("t2b", 7, "MR", "T2 COR"), Series("dwi", 3, "MR", "DWI"),
              Series("t2a", 2, "MR", "T2 AX"), Series("loc", 1, "MR", "Localizer")]
    preset = LayoutPreset("Neuro", 4, ("T2", "T2", "Diffusion", "T1"))
    assert [s.uid if s else None for s in match(preset, series)] == ["t2a", "t2b", "dwi", None]
    assert [s.uid if s else None for s in match(
        LayoutPreset("x", 2, ("", "Localizer")), series)] == [None, "loc"]
    assert preset.describe() == "T2 · T2 · Diffusion · T1"

    text = presets_to_json([preset, LayoutPreset("One", 1, ("CT",))])
    assert presets_from_json(text) == [preset, LayoutPreset("One", 1, ("CT",))]
    assert presets_from_json("not json") == []
    assert presets_from_json('[{"name": "a"}, {"name": "b", "count": 5, "kinds": []},'
                             ' {"name": "c", "count": 2, "kinds": ["CT"]},'
                             ' {"name": "c", "count": 1, "kinds": ["MR"]}]') == [
        LayoutPreset("c", 2, ("CT", ""))]             # padded; junk and repeats out


def test_TC_PRESET_01b_a_folder_read_as_series(tmp_path):
    """AC-067-2: the series of one study in a folder, each from its first image."""
    files = _study(tmp_path / "f", "1.2.3")
    other = _study(tmp_path / "f", "9.9.9", ((5, "CT", "Abdomen", 1),))
    (tmp_path / "f" / "notes.dcm").write_text("not DICOM")
    paths = sorted(str(p) for p in (tmp_path / "f").iterdir())
    series, firsts = study_series(paths, "1.2.3")
    assert sorted((s.number, s.kind, s.images) for s in series) == [
        (1, "Localizer", 1), (2, "T2", 3), (3, "Diffusion", 2), (4, "T1", 2)]
    assert firsts["1.2.3.2"] == files[2][0]           # instance 1, not the first name
    assert "9.9.9.5" not in firsts and other


# ── TC-PRESET-02 ─────────────────────────────────────────────────────────────

def test_TC_PRESET_02_save_the_layout(qtbot, tmp_path, qid, qmb):
    """AC-067-1: the layout and each slot's scan type are kept by name; the
    same name replaces; with no file open nothing is saved."""
    calls = qmb()
    a = _window(qtbot)
    assert a.save_layout_preset("Empty") is None
    assert calls[0][0] == "information"

    files = _study(tmp_path / "s", "1.2.3")
    a.set_slot_layout(4)
    for slot, number in zip(a.slots, (2, 3, None, 1)):
        if number:
            a.activate_slot(slot)
            a.load_file(files[number][0])
    qid("Neuro MR")
    preset = a.save_layout_preset()
    assert preset == LayoutPreset("Neuro MR", 4, ("T2", "Diffusion", "", "Localizer"))
    assert a.layout_presets() == [preset]
    assert "Saved the preset “Neuro MR”" in a.status_bar.currentMessage()

    a.set_slot_layout(2)
    again = a.save_layout_preset("Neuro MR")
    assert a.layout_presets() == [again] and again.count == 2
    assert "Replaced" in a.status_bar.currentMessage()
    assert a.settings.value(PRESETS_SETTING)          # kept in the settings

    qid("", ok=False)
    assert a.save_layout_preset() is None and a.layout_presets() == [again]


# ── TC-PRESET-03 ─────────────────────────────────────────────────────────────

def test_TC_PRESET_03_apply_to_the_open_study(qtbot, tmp_path):
    """AC-067-2: applied on the viewer, each slot gets its type from the open
    file's study; a slot whose type it lacks is emptied and named."""
    a = _window(qtbot)
    a.settings.setValue(PRESETS_SETTING, presets_to_json([
        LayoutPreset("Neuro", 3, ("T1", "T2", "Perfusion"))]))
    old = _study(tmp_path / "old", "7.7.7")
    a.set_slot_layout(4)
    for slot in a.slots[:4]:                          # another study everywhere
        a.activate_slot(slot)
        a.load_file(old[2][0])
    new = _study(tmp_path / "new", "1.2.3")
    _study(tmp_path / "new", "9.9.9")                 # a second study, same folder
    a.activate_slot(a.slots[0])
    a.load_file(new[1][0])                            # its localizer

    assert a.apply_layout_preset("Neuro")
    assert a.slot_layout == 3 and a.active_slot is a.slots[0]
    assert [_uid(s) for s in a.slots[:3]] == ["1.2.3.4", "1.2.3.2", None]
    assert a.slots[0].document.path == new[4][0]      # instance 1
    assert a.slots[1].document.path == new[2][0]
    assert "No Perfusion series for slot C in this study" in a.status_bar.currentMessage()
    assert a.slots[3].document.path == old[2][0]      # hidden, not the preset's

    a.slots[0].document.close()                       # nothing open: says so
    assert not a.apply_layout_preset("Neuro")
    assert not a.apply_layout_preset("No such preset")


# ── TC-PRESET-04 ─────────────────────────────────────────────────────────────

def test_TC_PRESET_04_apply_to_a_pacs_study(qtbot):
    """AC-067-3: on the PACS page, the selected study's series are matched
    and only those placed are retrieved."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("MR",), images=(1, 3, 2, 2))
        for k, info in enumerate((("MR", "Localizer"), ("MR", "T2 AX"), ("MR", "DWI"),
                                  ("MR", "T1 MPRAGE")), start=1):
            fake.series_info[f"1.{k}"] = info
        a = _app(qtbot, fake)
        a.settings.setValue(PRESETS_SETTING, presets_to_json([
            LayoutPreset("Neuro", 2, ("Diffusion", "T2"))]))
        page = a.pacs_page
        qtbot.waitUntil(lambda: bool(page.series), timeout=5000)
        assert a.apply_layout_preset("Neuro")
        assert not a.pacs_shown and a.slot_layout == 2
        assert fake.retrieved == ["1.2", "1.3"]       # in series order; nothing else
        assert [_uid(s) for s in a.slots[:2]] == ["1.3", "1.2"]
        assert pydicom.dcmread(a.slots[1].document.path).InstanceNumber == 1
        a.close()


def test_TC_PRESET_04b_a_pacs_study_lacking_every_type(qtbot):
    """AC-067-3: no series of the preset's types: nothing retrieved, said."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        a = _app(qtbot, fake)
        a.settings.setValue(PRESETS_SETTING, presets_to_json([
            LayoutPreset("Neuro", 2, ("Diffusion", "T2"))]))
        qtbot.waitUntil(lambda: bool(a.pacs_page.series), timeout=5000)
        assert not a.apply_layout_preset("Neuro")
        assert fake.retrieved == [] and a.pacs_shown
        assert "no Diffusion or T2 series" in a.status_bar.currentMessage()
        a.close()


# ── TC-PRESET-05 ─────────────────────────────────────────────────────────────

def test_TC_PRESET_05_menus(qtbot):
    """AC-067-4: View → Layout and the title bar list the presets to apply
    and delete; the PACS page lists them too."""
    a = _window(qtbot)
    a.apply_preset_menu.aboutToShow.emit()
    [none] = a.apply_preset_menu.actions()
    assert not none.isEnabled() and none.text().startswith("No presets yet")
    assert not a.delete_preset_menu.isEnabled()

    a.settings.setValue(PRESETS_SETTING, presets_to_json([
        LayoutPreset("Neuro", 2, ("T2", "")), LayoutPreset("CT", 1, ("CT",))]))
    a.presets_menu.aboutToShow.emit()
    texts = [act.text() for act in a.presets_menu.actions()]
    assert texts[:2] == ["Neuro  —  T2 · —", "CT  —  CT"]
    assert a.save_preset_action in a.presets_menu.actions()
    assert a.presets_button.menu() is a.presets_menu
    assert not a.presets_button.icon().isNull()
    assert a.pacs_page.preset_button.menu() is a.pacs_preset_menu

    a.delete_preset_menu.aboutToShow.emit()
    assert a.delete_preset_menu.isEnabled()
    a.delete_preset_menu.actions()[0].trigger()
    assert [p.name for p in a.layout_presets()] == ["CT"]
    assert "Deleted the preset “Neuro”" in a.status_bar.currentMessage()
