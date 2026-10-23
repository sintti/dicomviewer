"""SRS-077 — window presets.

TC-WPRE-01 .. TC-WPRE-12. Unit cases drive :func:`file_windows`, the presets
module and :func:`prepare_image`; the panel and window cases are Widget /
Integration. The design is
``aidocs/design/improvements/D4-pixel-probe-and-presets.md``.
"""

from __future__ import annotations

import json

import numpy as np
import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.window_presets import (
    CT_PRESETS, FILE, FULL, LUT, MODALITY, USER, WindowPreset, preset_list,
    user_presets_from_json, user_presets_to_json, with_preset,
)
from dicomviewer.render.voi import file_windows
from dicomviewer.ui.image_panel import DicomImagePanel, prepare_image
from dicomviewer.ui.window_presets_dialog import WindowPresetsDialog
from factory import _apply_pixels, ds_min

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

def _image(modality="CT", photometric="MONOCHROME2", windows=(), names=None):
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
    if modality:
        ds.Modality = modality
    _apply_pixels(ds, (np.arange(64, dtype=np.uint16) * 20).reshape(8, 8), photometric)
    if windows:
        ds.WindowCenter = [wc for wc, _ww in windows]
        ds.WindowWidth = [ww for _wc, ww in windows]
    if names is not None:
        ds.WindowCenterWidthExplanation = names
    return ds


def _lut_item(data, explanation=None):
    item = Dataset()
    item.add(DataElement(0x00283002, "US", [len(data), 0, 8]))
    item.add(DataElement(0x00283006, "US", [int(v) for v in data]))
    if explanation is not None:
        item.LUTExplanation = explanation
    return item


def _panel(qtbot):
    p = DicomImagePanel()
    qtbot.addWidget(p)
    p.resize(500, 400)
    p.show()
    qtbot.waitExposed(p)
    return p


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 850)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, tmp_path, ds, name):
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()


def _names(presets):
    return [p.name for p in presets]


def _combo_texts(panel):
    combo = panel._preset_combo
    return [combo.itemText(i) for i in range(combo.count()) if combo.itemText(i)]


# ── TC-WPRE-01 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_01_file_windows_named_in_order():
    """AC-077-3: each window pair, named by its explanation or "Window n", then
    each VOI LUT item, named by its LUT Explanation."""
    ds = _image(windows=((40, 400), (-600, 1500), (10, 0)), names=["SOFT", "LUNG", "BAD"])
    ds.VOILUTSequence = Sequence([_lut_item(range(64), "CURVE"), _lut_item(range(64))])
    found = file_windows(ds)
    assert [(w.name, w.wc, w.ww) for w in found[:2]] == [("SOFT", 40, 400), ("LUNG", -600, 1500)]
    assert [w.name for w in found[2:]] == ["CURVE", ""]     # width 0 left out
    assert all(w.lut_item is not None for w in found[2:])

    prepared = prepare_image(_image(windows=((40, 400), (300, 100))))
    assert [(p.name, p.source) for p in prepared.presets] == [
        ("Window 1", FILE), ("Window 2", FILE)]
    prepared = prepare_image(ds)
    assert _names(prepared.presets) == ["SOFT", "LUNG", "CURVE", "VOI LUT 2"]
    assert [p.source for p in prepared.presets[2:]] == [LUT, LUT]
    assert prepared.presets[2].voi is not None and prepared.modality == "CT"


def test_TC_WPRE_01b_monochrome1_windows_reflected_as_frames_are():
    """AC-077-3: a MONOCHROME1 file's windows are reflected through the same pivot
    as its frames, as the window it opens with is."""
    ds = _image(photometric="MONOCHROME1", windows=((300, 200), (600, 100)))
    prepared = prepare_image(ds)
    pivot = 63 * 20
    assert [(p.wc, p.ww) for p in prepared.presets] == [(pivot - 300, 200), (pivot - 600, 100)]
    assert (prepared.wc, prepared.ww) == (prepared.presets[0].wc, prepared.presets[0].ww)


def test_TC_WPRE_01c_functional_group_windows():
    """AC-077-3: an enhanced image's windows come from its Frame VOI LUT Sequence."""
    ds = _image(modality="MR")
    voi = Dataset()
    voi.WindowCenter = [100, 200]
    voi.WindowWidth = [50, 60]
    voi.WindowCenterWidthExplanation = ["A", "B"]
    group = Dataset()
    group.FrameVOILUTSequence = Sequence([voi])
    ds.SharedFunctionalGroupsSequence = Sequence([group])
    assert [(w.name, w.wc) for w in file_windows(ds)] == [("A", 100), ("B", 200)]


# ── TC-WPRE-02 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_02_list_order_and_keys(qtbot):
    """AC-077-3: the file's, then the modality group, then the user's for the
    modality or all, then the full range; keys 1-9 from the top, 0 full."""
    user = [WindowPreset("Mine CT", 1, 2, USER, "CT"), WindowPreset("Mine MR", 3, 4, USER, "MR"),
            WindowPreset("Everywhere", 5, 6, USER, "")]
    p = _panel(qtbot)
    p.set_window_presets(user)
    p.load_dataset(_image(windows=((40, 400), (-600, 1500)), names=["SOFT", "LUNG"]))
    presets = p.window_presets()
    assert _names(presets) == ["SOFT", "LUNG", "Soft tissue", "Lung", "Bone", "Brain",
                               "Mediastinum", "Mine CT", "Everywhere", "Full pixel range"]
    assert [p_.source for p_ in presets[2:7]] == [MODALITY] * 5
    assert presets[-1].source == FULL and (presets[-1].wc, presets[-1].ww) == (630, 1260)
    keys = p.preset_keys()
    assert [k for k, _ in keys] == ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]
    # Built-in hidden: the user's move up; an MR image has no built-in group.
    p.set_window_presets(user, built_in=False)
    assert _names(p.window_presets()) == ["SOFT", "LUNG", "Mine CT", "Everywhere",
                                          "Full pixel range"]
    p.set_window_presets(user)
    p.load_dataset(_image(modality="MR"))
    assert _names(p.window_presets()) == ["Mine MR", "Everywhere", "Full pixel range"]
    many = [WindowPreset(f"P{i}", i, 10, USER, "") for i in range(12)]
    p.set_window_presets(many)
    keys = p.preset_keys()
    assert keys[8][0] == "9" and keys[9][0] == "" and keys[-1] == ("0", p.window_presets()[-1])


# ── TC-WPRE-03 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_03_combo_applies_custom_and_reset(qtbot):
    """AC-077-4, AC-077-5: the combo shows the preset in force, its name and values;
    choosing one applies it; a slider move shows Custom; Reset goes back."""
    p = _panel(qtbot)
    p.load_dataset(_image(windows=((40, 400),), names=["SOFT"]))
    combo = p._preset_combo
    assert p.preset.name == "SOFT"
    assert combo.currentText() == "SOFT  ·  W 400  L 40"
    assert p.window_readout() == "W 400  L 40 · SOFT"
    lung = next(i for i in range(combo.count()) if combo.itemText(i).startswith("Lung"))
    combo.activated.emit(lung)
    assert p.window_level() == (-600, 1500) and p.preset.name == "Lung"
    assert combo.currentText() == "Lung  ·  W 1500  L -600"
    assert p.window_readout() == "W 1500  L -600 · Lung"
    assert combo.toolTip() == "W 1500  L -600 · Lung"

    p._wc_slider.setValue(-500)
    assert p.preset is None and combo.currentText() == "Custom"
    assert _combo_texts(p)[0] == "Custom"
    assert p.window_readout() == "W 1500  L -500 · Custom"
    p._drag_by(10, 0)                       # a window drag is the same
    assert p.preset is None

    p.reset_view()
    assert p.preset.name == "SOFT" and p.window_level() == (40, 400)
    assert "Custom" not in _combo_texts(p)
    # Its last entry asks to save, and puts the combo back.
    asked = []
    p.save_preset_requested.connect(lambda: asked.append(True))
    combo.activated.emit(combo.count() - 1)
    assert asked and combo.currentText().startswith("SOFT")


# ── TC-WPRE-04 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_04_lut_preset_brings_its_lut(qtbot):
    """AC-077-3, AC-077-4: a VOI LUT preset applies the LUT, and a window preset takes it off;
    a window over a LUT cannot be saved."""
    ds = _image(windows=((300, 200),))
    ds.VOILUTSequence = Sequence([_lut_item((np.arange(64) ** 2) // 16, "CURVE")])
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert p._voi is None and p.can_save_preset
    curve = next(x for x in p.window_presets() if x.name == "CURVE")
    assert curve.values == "VOI LUT"
    p.apply_preset(curve)
    assert p._voi is curve.voi and not p.can_save_preset
    assert p.window_readout().startswith("VOI LUT  W 255  L ")
    save = p._preset_combo.model().item(p._preset_combo.count() - 1)
    assert not save.isEnabled()
    p.apply_preset_key("1")
    assert p._voi is None and p.window_level() == (300, 200)


# ── TC-WPRE-05 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_WPRE_05_tool_rail_menu(qtbot, tmp_path):
    """AC-077-4: right-click or hold Window/Level for the active slot's presets,
    the one in force ticked and each key shown; choosing one applies it."""
    a = _app(qtbot)
    button = a.tool_rail.button_for("window")
    assert button.menu() is a.tool_rail.window_menu
    assert button.popupMode() == button.ToolButtonPopupMode.DelayedPopup
    assert button.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
    menu = a.tool_rail.window_menu
    a._fill_window_preset_menu(menu)
    assert [x.text() for x in menu.actions()] == ["No greyscale image in the active slot"]

    _open(a, qtbot, tmp_path, _image(windows=((40, 400),), names=["SOFT"]), "ct.dcm")
    a._fill_window_preset_menu(menu)
    entries = [x for x in menu.actions() if not x.isSeparator()]
    texts = [x.text() for x in entries]
    assert texts[0] == "SOFT  ·  W 400  L 40\t1"
    assert texts[2] == "Lung  ·  W 1500  L -600\t3"
    assert texts[-2].startswith("Full pixel range") and texts[-2].endswith("\t0")
    assert texts[-1] == "Save current as preset…"
    assert [x.isChecked() for x in entries[:2]] == [True, False]
    entries[2].trigger()
    assert a.image_panel.preset.name == "Lung"
    a._fill_window_preset_menu(a.window_preset_menu)       # View › Window Preset too
    ticked = [x.text() for x in a.window_preset_menu.actions() if x.isChecked()]
    assert ticked == ["Lung  ·  W 1500  L -600\t3"]


# ── TC-WPRE-06 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_WPRE_06_number_keys(qtbot, tmp_path):
    """AC-077-4: keys 1-9 and 0 apply to the active slot; not while typing."""
    a = _app(qtbot)
    assert [x.shortcut().toString() for x in a.preset_key_actions] == list("1234567890")
    _open(a, qtbot, tmp_path, _image(windows=((40, 400),), names=["SOFT"]), "ct.dcm")
    a.preset_key_actions[3].trigger()                       # key 4: Bone
    assert a.image_panel.preset.name == "Bone"
    a.preset_key_actions[9].trigger()                       # key 0
    assert a.image_panel.preset.source == FULL
    a.filter_box.setFocus()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is a.filter_box, timeout=2000)
    a.preset_key_actions[0].trigger()
    assert a.image_panel.preset.source == FULL               # not applied
    QTest.keyClick(a.filter_box, Qt.Key.Key_1)
    assert a.filter_box.text() == "1" and a.image_panel.preset.source == FULL
    # Pressed with the tags focused, a key is the window's.
    a.filter_box.clear()
    a.tag_tree.setFocus()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is a.tag_tree, timeout=2000)
    QTest.keyClick(a.tag_tree, Qt.Key.Key_2)
    assert a.image_panel.preset.name == "Soft tissue"


# ── TC-WPRE-07 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_WPRE_07_save_current_as_preset(qtbot, tmp_path, monkeypatch):
    """AC-077-5: Save current as preset… asks for a name and a scope, keeps it,
    and it is in force and listed under the user's."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, _image(windows=((40, 400),)), "ct.dcm")
    panel = a.image_panel
    panel._set_window_level(123, 456)
    assert panel.preset is None
    monkeypatch.setattr(a, "_ask_window_preset", lambda panel: ("Liver", True))
    panel.save_preset_requested.emit()                       # the combo's entry
    stored = json.loads(a.store.get(ss.WINDOW_PRESETS))
    assert stored == [{"name": "Liver", "modality": "CT", "wc": 123.0, "ww": 456.0}]
    assert panel.preset == WindowPreset("Liver", 123, 456, USER, "CT")
    assert panel._preset_combo.currentText() == "Liver  ·  W 456  L 123"
    assert _names(panel.window_presets())[-2] == "Liver"
    # Every slot is offered it.
    a.set_slot_layout(2)
    assert a.slots[1].image_panel._user_presets == [panel.preset]
    # The same name and modality replaces; all modalities is another.
    panel._set_window_level(10, 20)
    assert a.save_window_preset("Liver", True).wc == 10
    a.save_window_preset("Liver", False)
    assert [(p.name, p.modality, p.wc) for p in a.user_window_presets()] == [
        ("Liver", "CT", 10), ("Liver", "", 10)]
    # Cancelled: nothing kept.
    monkeypatch.setattr(a, "_ask_window_preset", lambda panel: None)
    assert a.save_window_preset() is None and len(a.user_window_presets()) == 2


# ── TC-WPRE-08 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_WPRE_08_settings_table(qtbot, tmp_path, monkeypatch):
    """AC-077-6: Settings › Viewing › Window presets… adds, changes, reorders
    and removes the user's; the built-in ones can be hidden, not changed."""
    a = _app(qtbot)
    a.store.set(ss.WINDOW_PRESETS, user_presets_to_json(
        [WindowPreset("One", 1, 10, USER, "CT"), WindowPreset("Two", 2, 20, USER, "")]))
    _open(a, qtbot, tmp_path, _image(), "ct.dcm")
    rows = {row.key: row for c in a._settings_categories() if c.name == "Viewing"
            for row in c.rows}
    assert rows["window_presets"].action == a.manage_window_presets

    def edit(dialog):
        table = dialog.table
        assert [table.topLevelItem(i).text(0) for i in range(2)] == ["One", "Two"]
        assert table.topLevelItem(1).text(1) == "All"
        # The built-in ones are not rows: only the checkbox says them.
        assert "Lung" in dialog.built_in.text()
        dialog.add_preset()
        new = table.topLevelItem(2)
        new.setText(0, "Three")
        new.setText(1, "mr")
        new.setText(2, "-5")
        table.setCurrentItem(table.topLevelItem(1))
        dialog.move_selected(-1)                    # Two above One
        table.setCurrentItem(table.topLevelItem(1))
        dialog.remove_selected()                    # One goes
        dialog.built_in.setChecked(False)
        return True

    monkeypatch.setattr(a, "_run_dialog", edit)
    assert a.manage_window_presets()
    assert [(p.name, p.modality, p.wc, p.ww) for p in a.user_window_presets()] == [
        ("Two", "", 2, 20), ("Three", "MR", -5, 400)]
    assert a.store.get(ss.BUILT_IN_PRESETS) is False
    assert _names(a.image_panel.window_presets()) == ["Two", "Full pixel range"]
    # Cancelled: nothing changes.
    monkeypatch.setattr(a, "_run_dialog", lambda dialog: False)
    assert not a.manage_window_presets()
    assert len(a.user_window_presets()) == 2


def test_TC_WPRE_08b_table_refuses_what_is_not_a_preset(qtbot):
    """AC-077-6: a row that is not a preset is named, and OK refused."""
    dialog = WindowPresetsDialog([WindowPreset("A", 1, 10, USER, "")], True)
    qtbot.addWidget(dialog)
    dialog.table.topLevelItem(0).setText(3, "wide")
    with pytest.raises(ValueError, match="Row 1: the centre and width must be numbers"):
        dialog.presets()
    dialog._accept_if_valid()
    assert dialog.result() == 0 and "Row 1" in dialog.error.text()
    dialog.table.topLevelItem(0).setText(3, "0")
    with pytest.raises(ValueError, match="width must be 1 or more"):
        dialog.presets()
    dialog.table.topLevelItem(0).setText(3, "5")
    dialog.add_preset()
    dialog.table.topLevelItem(1).setText(0, "A")
    with pytest.raises(ValueError, match="twice"):
        dialog.presets()


# ── TC-WPRE-09 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_09_kept_across_files_when_it_fits(qtbot):
    """AC-077-7: a user or modality preset stays in force on the next file if it is
    offered for it; otherwise the file's own first window; a file preset
    never carries over."""
    p = _panel(qtbot)
    p.set_window_presets([WindowPreset("Mine", 7, 70, USER, "CT")])
    p.load_dataset(_image(windows=((40, 400),)))
    p.apply_preset(next(x for x in p.window_presets() if x.name == "Lung"))
    p.load_dataset(_image(windows=((50, 500),)))
    assert p.preset.name == "Lung" and p.window_level() == (-600, 1500)
    p.reset_view()                                  # as it opened: with Lung
    assert p.preset.name == "Lung"
    p.apply_preset(next(x for x in p.window_presets() if x.name == "Mine"))
    p.load_dataset(_image(windows=((50, 500),)))
    assert p.preset.name == "Mine"
    p.load_dataset(_image(modality="MR", windows=((60, 600),)))
    assert p.preset.name == "Window 1" and p.window_level() == (60, 600)
    p.load_dataset(_image(modality="MR", windows=((70, 700),)))
    assert p.window_level() == (70, 700)            # the file's own, not the last file's


# ── TC-WPRE-10 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_10_full_range(qtbot):
    """AC-077-3, AC-077-4: opened at full range, or with no window in the file, the full range is
    the preset in force; key 0 applies it."""
    p = _panel(qtbot)
    p.load_dataset(_image())
    assert p.preset.source == FULL and p.window_level() == (630, 1260)
    p.full_range_on_open = True
    p.load_dataset(_image(windows=((40, 400),)))
    assert p.preset.source == FULL
    p.full_range_on_open = False
    p.load_dataset(_image(windows=((40, 400),)))
    p.apply_preset_key("0")
    assert p.preset.source == FULL and p.window_level() == (630, 1260)


# ── TC-WPRE-11 ───────────────────────────────────────────────────────────────

def test_TC_WPRE_11_user_presets_json():
    """AC-077-6: kept as JSON; an entry that is not a preset is left out, as is a
    second of the same name and modality."""
    text = json.dumps([
        {"name": "A", "modality": "ct", "wc": 1, "ww": 2},
        {"name": "A", "modality": "CT", "wc": 9, "ww": 9},
        {"name": "B", "wc": "x", "ww": 2},
        {"name": "", "wc": 1, "ww": 2},
        {"name": "C", "wc": 1, "ww": 0},
        {"name": "D", "wc": float("nan"), "ww": 2},
        "junk",
        {"name": "E", "modality": "", "wc": -5.5, "ww": 3},
    ])
    presets = user_presets_from_json(text)
    assert [(p.name, p.modality, p.wc, p.ww) for p in presets] == [
        ("A", "CT", 1, 2), ("E", "", -5.5, 3)]
    assert user_presets_from_json(user_presets_to_json(presets)) == presets
    assert user_presets_from_json("{not json") == []
    replaced, was = with_preset(presets, WindowPreset("E", 0, 1, USER, ""))
    assert was and replaced[1].wc == 0
    assert _names(preset_list((), "CT", presets)) == _names(CT_PRESETS) + ["A", "E"]


# ── TC-WPRE-12 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_WPRE_12_presets_per_slot(qtbot, tmp_path):
    """AC-077-4: presets apply per slot: a key applies to the active slot only."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    a.activate_slot(a.slots[0])
    _open(a, qtbot, tmp_path, _image(windows=((40, 400),)), "a.dcm")
    a.activate_slot(a.slots[1])
    _open(a, qtbot, tmp_path, _image(windows=((40, 400),)), "b.dcm")
    a.preset_key_actions[2].trigger()                       # key 3: Lung, in B
    assert a.slots[1].image_panel.preset.name == "Lung"
    assert a.slots[0].image_panel.preset.name == "Window 1"
