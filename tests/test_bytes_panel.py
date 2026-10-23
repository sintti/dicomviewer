"""SRS-076 — the Bytes tab, and the tags panel's row menu.

TC-BYTES-01 .. TC-BYTES-12 drive the tab over a real window (Widget /
Integration) and its reading of the bytes (Unit). The design is
``aidocs/design/improvements/D3-raw-element-inspector.md``.
"""

from __future__ import annotations

import struct
import time

import pydicom
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog
from pydicom.dataelem import DataElement
from pydicom.encaps import encapsulate
from pydicom.uid import ImplicitVRLittleEndian, JPEGBaseline8Bit

from dicomviewer.app import file_io as fileiomod
from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core import raw_bytes as rb
from dicomviewer.ui.bytes_view import END, NO_SELECTION, SEQUENCE, HEX, NUMBERS, TEXT
from dicomviewer.ui.tag_tree import element_rows
from factory import ds_min, ds_monochrome2, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

BYTES = ss.BYTES_TAB
PIXEL = "(7FE0,0010)"


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 900)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, path):
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()


def _write(ds, path):
    ds.save_as(str(path), enforce_file_format=False)
    return path


def _rows(a) -> dict:
    return {row.text(0): row for row in element_rows(a.tag_tree)}


def _grey(tmp_path, name="g.dcm"):
    return _write(ds_monochrome2(), tmp_path / name)


@pytest.fixture
def no_edit_dialog(monkeypatch):
    """Fail the test if an edit dialog is ever made."""
    class _Refused:
        def __init__(self, *a, **k):
            raise AssertionError("an edit dialog was opened")
    monkeypatch.setattr(fileiomod, "TagEditDialog", _Refused)


# ── TC-BYTES-01 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_01_row_menu(qtbot, tmp_path):
    """AC-076-1: every row's menu has Inspect Bytes, Copy Tag and Copy Value,
    and Edit Value… in an editing session, disabled where SRS-018 refuses."""
    a = _app(qtbot)
    _open(a, qtbot, _grey(tmp_path))
    rows = _rows(a)
    menu = a._build_row_menu(a.active_slot, rows["(0010,0010)"])
    names = [action.text() for action in menu.actions() if not action.isSeparator()]
    assert names == ["Inspect Bytes", "Copy Tag", "Copy Value", "Edit Value…"]
    assert menu.actions()[-1].isEnabled()
    menu.actions()[1].trigger()
    assert QGuiApplication.clipboard().text() == "(0010,0010)"
    menu.actions()[2].trigger()
    assert QGuiApplication.clipboard().text() == "Synthetic^Test"
    pixel_menu = a._build_row_menu(a.active_slot, rows[PIXEL])
    assert not pixel_menu.actions()[-1].isEnabled()
    pixel_menu.actions()[0].trigger()
    assert a.bottom_panel_shown and a.bottom_panel.current == BYTES
    assert a.bytes_page.found.number == PIXEL
    assert a.bytes_page.view.hasFocus() or a.focusWidget() is a.bytes_page.view


def test_TC_BYTES_01b_read_only_menu_and_ctrl_i(qtbot, tmp_path, editing_env, monkeypatch):
    """AC-076-1: a read-only session's menu has no Edit Value…; Ctrl+I opens
    the tab on the current row; the menu key's signal and Shift+F10 open it."""
    editing_env("0")
    a = _app(qtbot)
    _open(a, qtbot, _grey(tmp_path))
    item = _rows(a)["(0010,0020)"]
    names = [x.text() for x in a._build_row_menu(a.active_slot, item).actions()]
    assert "Edit Value…" not in names
    assert a.inspect_action.shortcut().toString() == "Ctrl+I"
    a.tag_tree.setCurrentItem(item)
    a.inspect_action.trigger()
    assert a.bottom_panel.current == BYTES and a.bottom_panel_shown
    assert a.bytes_page.found.number == "(0010,0020)"
    asked = []
    shown = []
    monkeypatch.setattr(a, "_exec_menu", lambda menu, _where: shown.append(
        [x.text() for x in menu.actions()]))
    a.tag_tree.customContextMenuRequested.connect(asked.append)
    a.tag_tree.setFocus()
    QTest.keyClick(a.tag_tree, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)
    assert len(asked) == 1
    assert shown and shown[0][0] == "Inspect Bytes"


# ── TC-BYTES-02 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["1", "0"])
def test_TC_BYTES_02_double_click_opens_bytes(qtbot, tmp_path, editing_env,
                                              no_edit_dialog, mode):
    """AC-076-2: a double-click on Pixel Data, a binary or UN element, or one
    that could not be decoded opens Bytes in either mode, never an editor."""
    editing_env(mode)
    ds = ds_monochrome2()
    ds.add(DataElement(0x00091010, "LO", "ACME"))
    ds.add(DataElement(0x00091011, "OB", b"\x01\x02\x03"))
    ds.add(DataElement(0x00281051, "DS", "1.5"))
    path = _write(ds, tmp_path / "d.dcm")
    # A comma decimal, which cannot be decoded when read (SRS-013).
    path.write_bytes(path.read_bytes().replace(b"1.5 ", b"1,5 "))
    a = _app(qtbot)
    _open(a, qtbot, path)
    rows = _rows(a)
    assert rows["(0028,1051)"].data(0, Qt.ItemDataRole.UserRole) is None
    for number, expected in ((PIXEL, None), ("(0009,1011)", b"\x01\x02\x03\x00"),
                             ("(0028,1051)", b"1,5 ")):
        a.set_bottom_panel_shown(False)
        a.tag_tree.itemDoubleClicked.emit(rows[number], 0)
        assert a.bottom_panel_shown and a.bottom_panel.current == BYTES
        assert a.bytes_page.found.number == number
        if expected is not None:
            assert a.bytes_page.shown_bytes == expected
    assert a.bytes_page.found.source == rb.FROM_VALUE        # as read, undecoded
    assert a.bytes_page.found.stored_vr == "DS"


# ── TC-BYTES-03 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_03_follows_the_selection(qtbot, tmp_path):
    """AC-076-3: while current, the tab follows the active slot's tags
    panel; a sequence and no selection say so."""
    a = _app(qtbot)
    _open(a, qtbot, _write(ds_topcon("rnfl"), tmp_path / "t.dcm"))
    a.tag_tree.setCurrentItem(None)
    a.bottom_panel.set_current(BYTES)
    a.set_bottom_panel_shown(True)
    page = a.bytes_page
    assert page.showing_message and page.message.text() == NO_SELECTION
    rows = _rows(a)
    a.tag_tree.setCurrentItem(rows["(0010,0020)"])
    assert not page.showing_message and page.found.number == "(0010,0020)"
    assert page.shown_bytes == b"SYN-001 "
    sequence = rows["(3F93,101F)"]
    a.tag_tree.setCurrentItem(sequence)
    assert page.message.text() == SEQUENCE
    a.tag_tree.setCurrentItem(sequence.child(0))         # an "Item 0" node
    assert page.message.text() == SEQUENCE
    inner = sequence.child(1).child(0)                   # inside the sequence
    a.tag_tree.setCurrentItem(inner)
    assert not page.showing_message
    assert page.found.number == inner.text(0)
    # Walking the tags with the keyboard walks the bytes.
    a.tag_tree.setCurrentItem(rows["(0010,0010)"])
    a.tag_tree.setFocus()
    QTest.keyClick(a.tag_tree, Qt.Key.Key_Down)
    assert page.found.number == a.tag_tree.currentItem().text(0)
    # Another tab current: it does not follow.
    a.bottom_panel.set_current(ss.PROBLEMS_TAB)
    a.tag_tree.setCurrentItem(rows["(0008,0060)"])
    assert page.found.number != "(0008,0060)"
    a.bottom_panel.set_current(BYTES)
    assert page.found.number == "(0008,0060)"


def test_TC_BYTES_03b_follows_the_active_slot(qtbot, tmp_path):
    """AC-076-3: it describes the active slot: activating another shows its
    current element; an empty slot has none."""
    a = _app(qtbot)
    _open(a, qtbot, _grey(tmp_path))
    a.inspect_bytes(_rows(a)[PIXEL])
    a.set_slot_layout(2)
    a.activate_slot(a.slots[1])
    assert a.bytes_page.message.text() == NO_SELECTION
    a.activate_slot(a.slots[0])
    assert a.bytes_page.found.number == PIXEL


# ── TC-BYTES-04 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_04_lengths_and_offset(qtbot, tmp_path):
    """AC-076-4: declared and present length, a difference in words, the
    offset in the file, and the end marker saying what is missing."""
    path = _write(ds_min(), tmp_path / "full.dcm")
    data = path.read_bytes()
    short = tmp_path / "short.dcm"
    short.write_bytes(data[:-6])                          # PatientID, 8 bytes, cut to 2
    a = _app(qtbot)
    _open(a, qtbot, short)
    a.inspect_bytes(_rows(a)["(0010,0020)"])
    page = a.bytes_page
    found = page.found
    assert (found.declared, found.present) == (8, 2)
    assert page.declared_fact.value.text() == "8 bytes"
    assert page.present_fact.value.text() == "2 bytes, 6 short"
    assert not page.present_fact.icon.isHidden()
    assert data[found.offset:found.offset + 2] == b"SY"
    assert page.offset_fact.value.text() == f"0x{found.offset:08X} ({found.offset})"
    assert page.view.end_lines() == [f"{END} 6 declared bytes are missing."]
    # A whole element has no warning.
    a.tag_tree.setCurrentItem(_rows(a)["(0008,0060)"])
    assert page.present_fact.value.text() == "2 bytes"
    assert page.present_fact.icon.isHidden()
    assert page.view.end_lines() == [END]


def test_TC_BYTES_04b_stored_vr_and_edits(qtbot, tmp_path, monkeypatch):
    """AC-076-4: the VR as stored, with the dictionary's when they differ;
    after an edit, the value as it would be written, without an offset."""
    ds = ds_min()
    # Manufacturer, stored as UN: kept as UN while it is written.
    monkeypatch.setattr(pydicom.config, "replace_un_with_known_vr", False)
    ds.add(DataElement(0x00080070, "UN", b"ACME"))
    path = _write(ds, tmp_path / "u.dcm")
    monkeypatch.setattr(pydicom.config, "replace_un_with_known_vr", True)
    a = _app(qtbot)
    _open(a, qtbot, path)
    a.inspect_bytes(_rows(a)["(0008,0070)"])
    page = a.bytes_page
    assert page.vr_fact.value.text() == "UN (dictionary: LO)"
    assert page.source_fact.isHidden()

    class _D:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return 1

        def get_result_value(self):
            return "NEW^NAME"
    monkeypatch.setattr(fileiomod, "TagEditDialog", _D)
    item = _rows(a)["(0010,0010)"]
    a.tag_tree.setCurrentItem(item)
    a._on_edit_requested(item.data(0, Qt.ItemDataRole.UserRole), item)
    assert page.found.source == rb.ENCODED
    assert page.shown_bytes == b"NEW^NAME"
    assert page.offset_fact.isHidden() and not page.source_fact.isHidden()


# ── TC-BYTES-05 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_05_three_readings(qtbot, tmp_path):
    """AC-076-5: Hex, Text and Numbers read the same bytes; the character set
    and the number VR can be chosen; a selection survives switching."""
    ds = ds_min()
    ds.add(DataElement(0x00091011, "OB", struct.pack("<4H", 1, 2, 513, 65535)))
    a = _app(qtbot)
    _open(a, qtbot, _write(ds, tmp_path / "n.dcm"))
    a.inspect_bytes(_rows(a)["(0009,1011)"])
    page = a.bytes_page
    view = page.view
    assert page.mode == HEX
    view.select(2, 6)
    assert page.selection_label.text() == "Selected 0x2–0x5 · 4 bytes"
    assert page.copy() == "02 00 01 02"
    page.set_mode(NUMBERS)
    assert view.selection() == (2, 6)
    assert page.vr_combo.currentText() == "US · little endian"
    assert page.copy() == "2\n513"
    page.vr_combo.setCurrentIndex(page.vr_combo.findData("SS"))
    page.vr_combo.activated.emit(page.vr_combo.currentIndex())
    view.clear_selection()
    assert page.copy() == "1\n2\n513\n-1"
    page.set_mode(TEXT)
    assert page.charset_combo.isVisible() and not page.vr_combo.isVisible()
    # Control characters as dots; bytes ASCII cannot read as U+FFFD.
    assert page.copy() == "······\ufffd\ufffd"


def test_TC_BYTES_05b_readings_unit():
    """AC-076-5: character sets and byte order."""
    assert rb.decoded_text("é\x01".encode("latin-1"), ["latin-1"]) == "é·"
    assert "�" in rb.decoded_text("é".encode("latin-1"), ["utf-8"])
    assert rb.decoded_text("é".encode("utf-8"), ["utf-8"]) == "é"
    data = struct.pack(">2H", 1, 258) + b"\x07"
    assert rb.numbers(data, "US", little=False) == [1, 258]
    assert rb.numbers(data, "US", little=True) == [256, 513]
    assert rb.leftover(data, "US") == 1
    assert rb.numbers(struct.pack("<d", 1.5), "FD", True) == [1.5]
    assert rb.parse_offset("0x40") == rb.parse_offset("40h") == rb.parse_offset("64") == 64
    assert rb.parse_offset("1f") == 31 and rb.parse_offset("zz") is None


def test_TC_BYTES_05c_charset_choice(qtbot, tmp_path):
    """AC-076-5: Text reads in the declared set, or a chosen one."""
    ds = ds_min()
    ds.SpecificCharacterSet = "ISO_IR 100"
    ds.PatientName = "Müller"
    a = _app(qtbot)
    _open(a, qtbot, _write(ds, tmp_path / "c.dcm"))
    a.inspect_bytes(_rows(a)["(0010,0010)"])
    page = a.bytes_page
    page.set_mode(TEXT)
    assert page.charset_combo.itemText(0) == "ISO_IR 100 (declared)"
    assert page.copy() == "Müller"
    page.charset_combo.setCurrentIndex(page.charset_combo.findText("ASCII"))
    page.charset_combo.activated.emit(page.charset_combo.currentIndex())
    assert page.copy() != "Müller"
    assert page.shown_bytes == "Müller".encode("latin-1")


# ── TC-BYTES-06 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_06_fragments(qtbot, tmp_path):
    """AC-076-6: encapsulated Pixel Data, fragment by fragment, the Basic
    Offset Table first."""
    ds = ds_monochrome2()
    ds.file_meta.TransferSyntaxUID = JPEGBaseline8Bit
    ds.PixelData = encapsulate([b"\xff\xd8frame-one\xff\xd9", b"\xff\xd8two\xff\xd9"],
                               has_bot=True)
    ds["PixelData"].VR = "OB"
    ds["PixelData"].is_undefined_length = True
    a = _app(qtbot)
    _open(a, qtbot, _write(ds, tmp_path / "e.dcm"))
    a.inspect_bytes(_rows(a)[PIXEL])
    page = a.bytes_page
    assert page.declared_fact.value.text() == "Undefined (encapsulated)"
    assert page.fragment_combo.isVisible()
    texts = [page.fragment_combo.itemText(i) for i in range(page.fragment_combo.count())]
    assert texts[1].startswith("Basic Offset Table · 8")
    assert texts[2].startswith("Fragment 1 of 2 · ")
    page.set_fragment(1)
    assert page.shown_bytes.startswith(b"\xff\xd8frame-one\xff\xd9")
    page.set_fragment(2)
    assert page.shown_bytes.startswith(b"\xff\xd8two\xff\xd9")
    assert page.found.file_name == "7FE00010.bin"


# ── TC-BYTES-07 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_07_three_megabytes(qtbot, tmp_path):
    """AC-076-7: a 3 MB value opens and scrolls without a visible delay."""
    ds = ds_min()
    ds.add(DataElement(0x00091011, "OB", bytes(range(256)) * (3 * 4096)))
    a = _app(qtbot)
    _open(a, qtbot, _write(ds, tmp_path / "big.dcm"))
    started = time.perf_counter()
    a.inspect_bytes(_rows(a)["(0009,1011)"])
    a.bytes_page.view.viewport().grab()
    opened = time.perf_counter() - started
    view = a.bytes_page.view
    started = time.perf_counter()
    for value in (view.verticalScrollBar().maximum() // 2, view.verticalScrollBar().maximum()):
        view.verticalScrollBar().setValue(value)
        view.viewport().grab()
    scrolled = time.perf_counter() - started
    assert a.bytes_page.found.present == 3 * 1024 * 1024
    assert opened < 1.0 and scrolled < 0.5
    assert view.go_to(3 * 1024 * 1024 - 1)
    assert view.selection() == (3 * 1024 * 1024 - 1, 3 * 1024 * 1024)


# ── TC-BYTES-08 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_08_copy_and_save(qtbot, tmp_path, monkeypatch):
    """AC-076-8: Copy and Save bytes… give what is shown, under the tag's
    name; the dataset is not modified."""
    a = _app(qtbot)
    _open(a, qtbot, _grey(tmp_path))
    a.inspect_bytes(_rows(a)[PIXEL])
    page = a.bytes_page
    asked = {}
    out = tmp_path / "out.bin"

    def save_name(_parent, _title, suggested, _filters):
        asked["name"] = suggested
        return str(out), ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save_name))
    assert page.save() == str(out)
    assert asked["name"] == "7FE00010.bin"
    pixels = a._dataset.PixelData
    assert out.read_bytes() == pixels
    page.view.select(0, 4)
    assert page.copy() == rb.hex_text(pixels[:4])
    assert QGuiApplication.clipboard().text() == rb.hex_text(pixels[:4])
    assert not a.document.modified
    assert a._dataset.PixelData == pixels


# ── TC-BYTES-09 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_09_keys_and_go_to(qtbot, tmp_path):
    """AC-076-5: the cursor moves by arrow keys, Shift extends the selection,
    Go to offset takes hex or decimal, and Esc goes back to the slot."""
    a = _app(qtbot)
    _open(a, qtbot, _grey(tmp_path))
    a.inspect_bytes(_rows(a)[PIXEL])
    page = a.bytes_page
    view = page.view
    view.setFocus()
    QTest.keyClick(view, Qt.Key.Key_Right)
    assert view.selection() == (1, 2)
    QTest.keyClick(view, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert view.selection() == (1, 18)
    page.offset_field.setText("0x40")
    QTest.keyClick(page.offset_field, Qt.Key.Key_Return)
    assert view.selection() == (64, 65)
    page.offset_field.setText("100")
    QTest.keyClick(page.offset_field, Qt.Key.Key_Return)
    assert view.selection() == (100, 101)
    page.offset_field.setText("9999")
    QTest.keyClick(page.offset_field, Qt.Key.Key_Return)
    assert view.selection() == (100, 101)
    assert "There is no byte at 9999" in page.offset_field.toolTip()
    view.setFocus()
    QTest.keyClick(view, Qt.Key.Key_Escape)
    assert a.bottom_panel_shown
    assert not a._focus_in_panel()


# ── TC-BYTES-10 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_10_tab_kept_between_sessions(qtbot, tmp_path):
    """AC-076-3: Bytes is a panel tab like Problems, its choice kept."""
    a = _app(qtbot)
    a.bottom_panel.set_current(BYTES)
    assert a.store.get(ss.PANEL_TAB) == BYTES
    assert a.bottom_panel.badge(BYTES) == ""
    assert a.bottom_panel._badges[BYTES].isHidden()
    b = DicomViewerApp()
    qtbot.addWidget(b)
    assert b.bottom_panel.current == BYTES


# ── TC-BYTES-11 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_11_reading_from_the_file(tmp_path):
    """AC-076-4: bytes come from the file while it is the one read, and are
    encoded from the value once it is not."""
    path = _write(ds_min(), tmp_path / "r.dcm")
    ds = pydicom.dcmread(str(path), force=True)
    stored = rb.StoredFile.of(str(path))
    found = rb.element_bytes(ds, ds[0x00100010], stored)
    assert found.source == rb.FROM_FILE and found.data == b"Synthetic^Test"
    assert found.stored_vr == "PN" and found.declared == 14
    path.write_bytes(path.read_bytes() + b"\0\0")         # changed on disk
    found = rb.element_bytes(ds, ds[0x00100010], stored)
    assert found.source == rb.ENCODED and found.offset is None
    assert found.data == b"Synthetic^Test"


def test_TC_BYTES_11b_implicit_vr(tmp_path):
    """AC-076-4: an implicit VR file stores no VR; the length is still read."""
    ds = ds_min()
    ds.file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
    path = tmp_path / "i.dcm"
    ds.save_as(str(path), implicit_vr=True, little_endian=True, enforce_file_format=False)
    read = pydicom.dcmread(str(path), force=True)
    found = rb.element_bytes(read, read[0x00100020], rb.StoredFile.of(str(path)))
    assert found.stored_vr == "" and found.dictionary_vr == "LO"
    assert found.declared == 8 and found.data == b"SYN-001 "


# ── TC-BYTES-12 ──────────────────────────────────────────────────────────────

def test_TC_BYTES_12_double_click_still_edits_text(qtbot, tmp_path, monkeypatch):
    """AC-076-2: a text element's double-click is still the edit gesture."""
    opened = []

    class _D:
        def __init__(self, *a, **k):
            opened.append(True)

        def exec(self):
            return 0
    monkeypatch.setattr(fileiomod, "TagEditDialog", _D)
    a = _app(qtbot)
    _open(a, qtbot, _grey(tmp_path))
    a.tag_tree.itemDoubleClicked.emit(_rows(a)["(0010,0010)"], 0)
    assert opened == [True]
    assert not a.bottom_panel_shown
