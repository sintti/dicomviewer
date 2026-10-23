"""SRS-073 — names for private elements from DCMTK's private dictionary.

TC-PRIV-01 .. TC-PRIV-10. Unit cases drive :mod:`dicomviewer.core.private_dict`;
the tags panel and export cases are Widget.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import runpy
from pathlib import Path

import pytest
from pydicom import Dataset, Sequence

from dicomviewer.core import private_dict as pdict
from dicomviewer.core.private_dict import (
    DCMTK, PYDICOM, creator_of, parse, private_entry,
)
from dicomviewer.core.tag_export import tags_csv
from dicomviewer.ui.tag_tree import DicomTagTree, is_group

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "dicomviewer" / "data" / "dcmtk"


def _private(*blocks):
    """A dataset with, for each (group, block, creator, {offset: (VR, value)}),
    the creator at (group,00bb) and its elements at (group,bbee)."""
    ds = Dataset()
    ds.PatientID = "P"
    for group, block, creator, elements in blocks:
        ds.add_new((group << 16) | block, "LO", creator)
        for offset, (vr, value) in elements.items():
            ds.add_new((group << 16) | (block << 8) | offset, vr, value)
    return ds


# ── TC-PRIV-01 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_01_the_bundled_dictionary_and_its_licence():
    """AC-073-1: the bundled private.dic is DCMTK's, unmodified, every entry
    reads, and its BSD licence is beside it naming the file it came from."""
    text = (DATA / "private.dic").read_text(encoding="utf-8")
    notice = (DATA / "COPYRIGHT").read_text(encoding="utf-8")
    digest = hashlib.sha256((DATA / "private.dic").read_bytes()).hexdigest()
    assert digest in notice                                # the pinned file
    assert re.search(r"commit\s+[0-9a-f]{40}", notice)
    assert "Copyright (C) 1994-2026, OFFIS e.V." in notice
    assert "Redistribution and use in source and binary forms" in notice
    entries = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    dictionary = parse(text)
    assert all(pdict.PrivateDictionary().add_line(line) for line in entries)
    assert len(dictionary) >= 2800
    assert len(dictionary.creators) >= 130
    assert pdict.baseline() is pdict.baseline()            # read once


# ── TC-PRIV-02 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_02_by_creator_and_offset_in_any_block():
    """AC-073-2: an element is found by its creator and its offset, whichever
    block the creator was given."""
    for block in (0x10, 0x11, 0x4F):
        ds = _private((0x0019, block, "1.2.840.113681", {0x11: ("ST", "x")}))
        entry = private_entry(ds, (0x0019 << 16) | (block << 8) | 0x11)
        assert entry.name == "CRImageIPParamsSingle"
        assert (entry.vr, entry.source) == ("ST", DCMTK)


# ── TC-PRIV-03 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_03_the_same_tag_under_two_creators():
    """AC-073-2: the same group and offset are different elements under
    different creators, in one file."""
    ds = _private((0x0019, 0x10, "1.2.840.113681", {0x10: ("ST", "a")}),
                  (0x0019, 0x11, "DLX_SERIE_01", {0x10: ("DS", "1")}))
    assert private_entry(ds, 0x00191010).name == "CRImageParamsCommon"
    assert private_entry(ds, 0x00191110).name == "InjectorDelay"


# ── TC-PRIV-04 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_04_fixed_elements_and_odd_group_ranges():
    """AC-073-3: a four-digit element matches only itself; a -o- group range
    matches its odd groups only."""
    dictionary = pdict.baseline()
    assert dictionary.lookup(0x0025, "CMR42 CIRCLECVI", 0x1010).name == "WorkspaceID"
    assert dictionary.lookup(0x0025, "CMR42 CIRCLECVI", 0x1110) is None
    assert dictionary.lookup(0x7003, "DLX_ANNOT_01", 0x1104).name == "TextAnnotation"
    assert dictionary.lookup(0x70FF, "DLX_ANNOT_01", 0x1004).name == "TextAnnotation"
    assert dictionary.lookup(0x7002, "DLX_ANNOT_01", 0x1104) is None
    assert dictionary.lookup(0x7101, "DLX_ANNOT_01", 0x1104) is None


# ── TC-PRIV-05 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_05_pydicom_answers_what_dcmtk_does_not():
    """AC-073-4: a creator DCMTK lacks is named from pydicom's dictionary; an
    element neither names keeps no entry; DCMTK's "Unknown" is not a name."""
    ds = _private((0x3711, 0x10, "A.L.I. Technologies, Inc.", {0x01: ("LO", "f")}),
                  (0x0009, 0x10, "ACUSON", {0x00: ("IS", "1")}),
                  (0x0011, 0x10, "NOBODY KNOWS ME", {0x01: ("LO", "z")}))
    entry = private_entry(ds, 0x37111001)
    assert (entry.name, entry.source) == ("Filename", PYDICOM)
    assert private_entry(ds, 0x00091000) is None           # Unknown in both
    assert private_entry(ds, 0x00111001) is None


# ── TC-PRIV-06 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_06_what_is_not_a_private_data_element():
    """AC-073-5: public elements, the creators themselves and an element
    whose block has no creator have no entry."""
    ds = _private((0x0019, 0x10, "1.2.840.113681", {0x10: ("ST", "a")}))
    ds.add_new(0x00191210, "ST", "orphan")                  # block 12: no creator
    assert private_entry(ds, 0x00100020) is None            # Patient ID
    assert private_entry(ds, 0x00190010) is None            # the creator
    assert private_entry(ds, 0x00191210) is None
    assert creator_of(ds, 0x00191210) is None


# ── TC-PRIV-07 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_07_creator_padding_and_bytes():
    """AC-073-2: a creator padded with spaces, or still bytes, is matched."""
    ds = _private((0x0019, 0x10, "DLX_SERIE_01 ", {0x10: ("DS", "1")}))
    assert private_entry(ds, 0x00191010).name == "InjectorDelay"
    ds[0x00190010].value = b"DLX_SERIE_01"
    assert creator_of(ds, 0x00191010) == "DLX_SERIE_01"
    assert private_entry(ds, 0x00191010).name == "InjectorDelay"


# ── TC-PRIV-08 ───────────────────────────────────────────────────────────────

def _rows(tree):
    def walk(item):
        yield item
        for i in range(item.childCount()):
            yield from walk(item.child(i))
    root = tree.invisibleRootItem()
    for i in range(root.childCount()):
        yield from (row for row in walk(root.child(i)) if not is_group(row))


def test_TC_PRIV_08_the_tags_panel_shows_the_name_and_where_it_came_from(qtbot):
    """AC-073-6: the Description column shows the dictionary's name; its
    tooltip names the creator and the dictionary, and a VR that differs.
    Inside a sequence item the item's own creator decides."""
    item = Dataset()
    item.add_new(0x00190010, "LO", "DLX_SERIE_01")
    item.add_new(0x00191010, "DS", "2")
    ds = _private((0x0019, 0x10, "1.2.840.113681", {0x10: ("UN", b"raw ")}))
    ds.add_new(0x00400275, "SQ", Sequence([item]))
    tree = DicomTagTree()
    qtbot.addWidget(tree)
    tree.populate(ds)
    rows = {(row.text(0), row.text(2)): row for row in _rows(tree)}
    top = rows[("(0019,1010)", "CRImageParamsCommon")]
    tip = top.toolTip(2)
    assert "Private Creator: 1.2.840.113681" in tip
    assert "From DCMTK private.dic" in tip
    assert "The dictionary gives VR ST; the file has UN." in tip
    assert ("(0019,1010)", "InjectorDelay") in rows          # the item's creator
    assert rows[("(0010,0020)", "PatientID")].toolTip(2) == ""
    tree.filter("crimageparams")                              # found by its name
    assert not top.isHidden()


# ── TC-PRIV-09 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_09_the_tag_csv_names_private_elements():
    """AC-073-7: the tag CSV's Name column carries the same name."""
    ds = _private((0x0019, 0x10, "DLX_SERIE_01", {0x10: ("DS", "1")}))
    rows = list(csv.reader(io.StringIO(tags_csv(ds).data.decode("utf-8-sig"))))
    names = {row[1]: row[2] for row in rows[1:]}
    assert names["(0019,1010)"] == "InjectorDelay"
    assert names["(0010,0020)"] == "Patient ID"


# ── TC-PRIV-10 ───────────────────────────────────────────────────────────────

def test_TC_PRIV_10_the_installers_carry_the_dictionary_and_its_licence(tmp_path):
    """AC-073-8: the PyInstaller spec bundles the folder, py2app the whole
    package, and the third-party notices reproduce the licence."""
    spec = (REPO_ROOT / "dicomviewer.spec").read_text()
    assert '("dicomviewer/data/dcmtk", "dicomviewer/data/dcmtk")' in spec
    setup = (REPO_ROOT / "setup.py").read_text()
    assert '"packages": ["dicomviewer"' in setup
    notices = runpy.run_path(str(REPO_ROOT / "packaging" / "third_party_notices.py"))
    text = notices["write_notices"](tmp_path / "N.txt").read_text()
    assert "DCMTK private tag dictionary (private.dic)" in text
    assert "Copyright (C) 1994-2026, OFFIS e.V." in text
