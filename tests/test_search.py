"""SRS-041 — search across the dataset (Unit / Widget / Integration).

Two halves. ``dicomviewer.core.search`` decides what text a row is searched
against, which is where the two blind spots in the displayed text are closed:
a value past the display cap, and the contents of a binary block. ``DicomTagTree``
then matches against it and steps through the matches, and the window reports
the count.

TC-SEARCH-01 .. TC-SEARCH-33.
"""

from __future__ import annotations

import json

import pytest
from pydicom.dataelem import DataElement
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QMenu

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.search import (
    DECODE_LIMIT, MIN_PRINTABLE_RUN, printable_runs, search_text,
)
from dicomviewer.core.values import MAX_VALUE_LENGTH, format_value
from dicomviewer.ui.tag_tree import SEARCH_ROLE, DicomTagTree
from factory import bad_element, ds_min, ds_nested_sq, ds_topcon, rnfl_payload

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

def _walk(item):
    yield item
    for i in range(item.childCount()):
        yield from _walk(item.child(i))


def _all_rows(tree):
    root = tree.invisibleRootItem()
    for i in range(root.childCount()):
        yield from _walk(root.child(i))


def _visible_rows(tree):
    return [r for r in _all_rows(tree) if not r.isHidden()]


def _row_for_tag(tree, tag_text):
    return next(r for r in _all_rows(tree) if r.text(0) == tag_text)


def _long_comment(length=MAX_VALUE_LENGTH * 3, needle="BURIED-NEEDLE"):
    """An ST value whose needle sits well past the display truncation point."""
    filler = "x" * (MAX_VALUE_LENGTH + 50)
    tail = "y" * max(0, length - len(filler) - len(needle))
    return filler + needle + tail


#: Three elements sharing one needle, at ascending tags so that document order
#: is known: pydicom iterates a dataset's keys in tag order.
NEEDLE = "findme"
_NEEDLE_TAGS = ["(0008,0070)", "(0008,1030)", "(0008,1090)"]


def _ds_with_needles():
    ds = ds_min()
    ds.Manufacturer = "FINDME-MAKER"
    ds.StudyDescription = "FINDME-STUDY"
    ds.ManufacturerModelName = "FINDME-MODEL"
    return ds


# ══ core/search.py ═══════════════════════════════════════════════════════════

# ── TC-SEARCH-01 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_01_value_returned_past_the_display_truncation():
    """AC-041-1 — the untruncated value is searchable, unlike the display text."""
    text = _long_comment()
    element = DataElement(0x00084000, "LT", text)

    assert "BURIED-NEEDLE" not in format_value(element), (
        "fixture is wrong: the needle must sit past the display cap"
    )
    assert "BURIED-NEEDLE" in search_text(element)


# ── TC-SEARCH-02 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_02_binary_bytes_read_as_text():
    """AC-041-2 — text inside a binary value is searchable."""
    payload = json.dumps(rnfl_payload()).encode()
    element = DataElement(0x3F931023, "UN", payload)

    found = search_text(element)
    assert "12_ST" in found
    assert "Total" in found


# ── TC-SEARCH-03 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_03_pixel_data_is_not_read():
    """AC-041-3 — pixel data is never scanned, whatever its size."""
    element = DataElement(0x7FE00010, "OW", b"\x01\x02" * 4096)
    assert search_text(element) == ""


# ── TC-SEARCH-04 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_04_sequence_itself_contributes_nothing():
    """AC-041-3 — an SQ's items are rows of their own and searched as those."""
    ds = ds_nested_sq(2)
    sq = next(ds[tag] for tag in ds.keys() if ds[tag].VR == "SQ")
    assert search_text(sq) == ""


# ── TC-SEARCH-05 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_05_oversized_binary_is_not_read():
    """AC-041-4 — a binary value above the decode limit is skipped entirely."""
    payload = b"FINDME" + b"\x00" * (DECODE_LIMIT + 1)
    element = DataElement(0x3F931023, "UN", payload)
    assert search_text(element) == ""


# ── TC-SEARCH-06 ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kind", ["undecodable_un", "sq_len_raises"])
def test_TC_SEARCH_06_element_that_raises_yields_empty_not_an_exception(kind):
    """AC-041-5 — an unreadable element costs its own row a match, nothing more.

    The third ``ds_bad_element`` kind, ``comma_ds``, is deliberately not here:
    it raises when the element is fetched *from the dataset*, so it never
    reaches ``search_text`` at all. ``DicomTagTree.populate`` catches it one
    level up and renders the decode-error row that TC-TREE-09 covers.
    """
    assert search_text(bad_element(kind)) == ""


# ── TC-SEARCH-07 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_07_binary_vr_holding_str_is_searched_as_str():
    """AC-041-2 — finding S3: a UN element can hold str after an edit."""
    element = DataElement(0x3F931023, "UN", '{"Total": 95.0}')
    assert "Total" in search_text(element)


# ── TC-SEARCH-08 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_08_printable_runs_keeps_long_runs_and_drops_short_ones():
    """AC-041-4 — the strings(1) heuristic: incidental fragments are dropped."""
    short = "a" * (MIN_PRINTABLE_RUN - 1)
    long = "b" * (MIN_PRINTABLE_RUN + 2)
    out = printable_runs(f"{short}\x00{long}\x00{short}")

    assert long in out
    assert short not in out


# ── TC-SEARCH-09 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_09_printable_runs_are_not_matchable_across_the_gap():
    """AC-041-4 — two runs are not adjacent in the data and must not read so."""
    out = printable_runs("AAAA\x00\x00BBBB")
    assert "AAAA" in out and "BBBB" in out
    assert "AAAABBBB" not in out


# ══ DicomTagTree ═════════════════════════════════════════════════════════════

# ── TC-SEARCH-10 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_10_filter_finds_a_value_past_the_display_truncation():
    """AC-041-1 — the blind spot the displayed-text filter had."""
    ds = ds_min()
    ds.add(DataElement(0x00084000, "LT", _long_comment()))
    tree = DicomTagTree()
    tree.populate(ds)

    tree.filter("buried-needle")

    assert tree.match_count == 1
    assert tree.match_position == 0        # narrowed, not yet stepped into
    assert _visible_rows(tree) == tree._matches


# ── TC-SEARCH-11 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_11_filter_finds_text_inside_a_private_binary_block():
    """AC-041-2 — "where is this actually stored?" inside a UN payload."""
    tree = DicomTagTree()
    tree.populate(ds_topcon("rnfl_bytes"))

    tree.filter("12_st")

    assert tree.match_count == 1
    payload_row = tree._matches[0]
    assert payload_row.text(0) == "(3F93,1023)"
    # The row still *displays* the byte-count caption; only the search sees in.
    assert payload_row.text(3).startswith("[Binary:")


# ── TC-SEARCH-12 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_12_search_text_stored_only_when_it_adds_something():
    """AC-041-6 — an ordinary short value is not duplicated onto the row."""
    ds = ds_min()
    ds.add(DataElement(0x00084000, "LT", _long_comment()))
    tree = DicomTagTree()
    tree.populate(ds)

    short_row = _row_for_tag(tree, "(0010,0010)")       # PatientName
    long_row = _row_for_tag(tree, "(0008,4000)")

    assert short_row.data(0, SEARCH_ROLE) is None
    assert long_row.data(0, SEARCH_ROLE) is not None
    # Stored lower-cased: the filter lower-cases its query once, not the tree
    # on every keystroke.
    assert long_row.data(0, SEARCH_ROLE).islower()


# ── TC-SEARCH-13 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_13_ancestors_kept_for_context_are_not_matches():
    """AC-041-7 — next/previous step onto matching rows, not onto their parents."""
    tree = DicomTagTree()
    tree.populate(ds_topcon("rnfl_bytes"))

    tree.filter("12_st")

    # The SQ and its Item row stay visible so the match has context...
    visible = _visible_rows(tree)
    assert len(visible) > tree.match_count
    # ...but only the payload row is a match.
    assert tree.match_count == 1


# ── TC-SEARCH-14 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_14_matches_are_collected_in_document_order():
    """AC-041-7 — stepping follows the order the tree is read in."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())

    tree.filter(NEEDLE)

    assert [r.text(0) for r in tree._matches] == _NEEDLE_TAGS


# ── TC-SEARCH-15 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_15_next_match_steps_forward_and_wraps():
    """AC-041-8 — forward stepping wraps at the end."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())
    tree.filter(NEEDLE)
    total = tree.match_count
    assert total == len(_NEEDLE_TAGS)

    positions = []
    for _ in range(total + 1):
        assert tree.next_match() is True
        positions.append(tree.match_position)

    assert positions == list(range(1, total + 1)) + [1]


# ── TC-SEARCH-16 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_16_previous_match_from_a_fresh_filter_lands_on_the_last():
    """AC-041-8 — stepping back from a fresh filter reaches the end of the file."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())
    tree.filter(NEEDLE)

    assert tree.previous_match() is True
    assert tree.match_position == tree.match_count


# ── TC-SEARCH-17 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_17_stepping_selects_and_the_selection_is_a_match():
    """AC-041-8 — the step moves the current row, which is how it is a jump."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())
    tree.filter(NEEDLE)

    tree.next_match()
    assert tree.currentItem() is tree._matches[0]


# ── TC-SEARCH-18 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_18_no_matches_leaves_stepping_a_no_op():
    """AC-041-9 — a query matching nothing cannot be stepped."""
    tree = DicomTagTree()
    tree.populate(ds_min())

    tree.filter("no-such-text-anywhere")

    assert tree.match_count == 0
    assert tree.next_match() is False
    assert tree.previous_match() is False
    assert tree.match_position == 0


# ── TC-SEARCH-19 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_19_clearing_the_filter_empties_the_match_set():
    """AC-041-9 — an empty query is not a query, so it matches nothing."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())
    tree.filter(NEEDLE)
    assert tree.match_count > 0

    tree.filter("")

    assert tree.match_count == 0
    assert all(not r.isHidden() for r in _all_rows(tree))


# ── TC-SEARCH-20 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_20_repopulate_drops_the_previous_match_set(qtbot):
    """AC-041-10 — clear() frees the rows, so the list cannot outlive them."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())
    tree.filter(NEEDLE)
    assert tree.match_count > 0

    seen = []
    tree.matches_changed.connect(lambda pos, count: seen.append((pos, count)))
    tree.populate(ds_min())

    assert tree.match_count == 0
    assert tree.match_position == 0
    assert seen[-1] == (0, 0)
    assert tree.next_match() is False


# ══ Window integration ═══════════════════════════════════════════════════════

# ── TC-SEARCH-21 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_21_match_label_reports_total_then_position(qtbot):
    """AC-041-11 — the count is beside the field, and becomes a position."""
    win = DicomViewerApp()
    qtbot.addWidget(win)
    win.tag_tree.populate(_ds_with_needles())

    assert win.match_label.text() == ""
    assert not win.next_match_action.isEnabled()

    win.filter_box.setText(NEEDLE)
    qtbot.waitUntil(lambda: win.tag_tree.match_count > 0, timeout=2000)
    total = win.tag_tree.match_count
    assert win.match_label.text() == f"{total} matches"
    assert win.next_match_action.isEnabled()
    assert win.prev_match_action.isEnabled()

    win.next_match_action.trigger()
    assert win.match_label.text() == f"1 / {total}"

    win.filter_box.setText("no-such-text-anywhere")
    qtbot.waitUntil(lambda: win.match_label.text() == "No matches", timeout=2000)
    assert not win.next_match_action.isEnabled()


# ── TC-SEARCH-22 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_22_return_in_the_filter_field_steps_to_the_next_match(qtbot):
    """AC-041-12 — Enter steps, the habit every search field teaches."""
    win = DicomViewerApp()
    qtbot.addWidget(win)
    win.tag_tree.populate(_ds_with_needles())
    win.filter_box.setText(NEEDLE)

    win.filter_box.returnPressed.emit()

    assert win.tag_tree.match_position == 1
    win.filter_box.returnPressed.emit()
    assert win.tag_tree.match_position == 2


# ── TC-SEARCH-23 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_23_find_action_focuses_the_filter_field(qtbot):
    """AC-041-12 — the standard Find sequence reaches the search box."""
    win = DicomViewerApp()
    qtbot.addWidget(win)
    # Shown because a window that was never shown has no focus widget at all,
    # so the assertion below would pass vacuously against a broken action.
    win.show()

    find = next(
        action
        for menu in win.menuBar().findChildren(QMenu)
        for action in menu.actions()
        if action.text().replace("&", "").startswith("Find Tag or Value")
    )
    assert find.shortcut() == QKeySequence(QKeySequence.StandardKey.Find)

    win.filter_box.setText("seed")
    find.trigger()

    # ``hasFocus`` additionally requires the window to be *active*, which it
    # never is under the offscreen platform; the window's own focus widget is
    # the part this action is responsible for.
    assert win.focusWidget() is win.filter_box
    assert win.filter_box.selectedText() == "seed"


# ── TC-SEARCH-24 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_24_editing_a_row_refreshes_its_search_text():
    """AC-041-13 — an edited value stops matching what it used to hold.

    The display text is refreshed on an edit, and the search text behind the
    row has to move with it or the filter goes on finding a value that is no
    longer in the dataset.
    """
    ds = ds_min()
    ds.add(DataElement(0x00084000, "LT", _long_comment()))
    tree = DicomTagTree()
    tree.populate(ds)
    row = _row_for_tag(tree, "(0008,4000)")

    tree.filter("buried-needle")
    assert tree.match_count == 1

    element = ds[0x00084000]
    element.value = _long_comment(needle="OTHER-NEEDLE")
    tree.refresh_row(row, element)

    tree.filter("buried-needle")
    assert tree.match_count == 0
    tree.filter("other-needle")
    assert tree.match_count == 1


# ── TC-SEARCH-25 ─────────────────────────────────────────────────────────────

def test_TC_SEARCH_25_editing_to_a_short_value_clears_the_search_text():
    """AC-041-13 — the stored text is cleared, not merely overwritten."""
    ds = ds_min()
    ds.add(DataElement(0x00084000, "LT", _long_comment()))
    tree = DicomTagTree()
    tree.populate(ds)
    row = _row_for_tag(tree, "(0008,4000)")
    assert row.data(0, SEARCH_ROLE) is not None

    element = ds[0x00084000]
    element.value = "short"
    tree.refresh_row(row, element)

    assert row.data(0, SEARCH_ROLE) is None
    assert row.text(3) == "short"


# ── TC-SEARCH-26 .. 29 : binary content is read with less noise (audit P2 item 19)

def _random_bytes(n, seed=19):
    import numpy as np
    raw = np.random.default_rng(seed).integers(0, 256, n, dtype=np.uint8).tobytes()
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    raise AssertionError("fixture is wrong: random bytes decoded as UTF-8")


def test_TC_SEARCH_26_random_binary_keeps_only_printable_ascii_runs():
    """AC-041-4 — read as latin-1, three random bytes in four were printable,
    so a binary blob became mostly runs of noise that short queries matched."""
    raw = _random_bytes(8192)
    text = search_text(DataElement(0x00091010, "UN", raw))
    assert text.isascii()
    runs = text.split("\n")
    assert all(len(r) >= MIN_PRINTABLE_RUN for r in runs)
    # About an eighth of what the latin-1 reading kept.
    latin1 = printable_runs(raw.decode("latin-1"))
    assert len(text) * 4 < len(latin1)


def test_TC_SEARCH_27_single_byte_text_read_as_un_is_still_found():
    """AC-041-4 — a private text element in ISO_IR 100 that lost its VR reads
    as UN; it is nearly all printable latin-1, so it is read as that."""
    raw = "Mäkinen^Erkka Öljymäki".encode("latin-1") + b"\x00"
    assert "Mäkinen^Erkka Öljymäki" in search_text(DataElement(0x00091010, "UN", raw))


def test_TC_SEARCH_28_utf8_text_keeps_its_non_ascii_characters():
    payload = json.dumps({"operator": "Müller", "note": "ääkköset"},
                         ensure_ascii=False).encode()
    text = search_text(DataElement(0x3F931023, "UN", payload))
    assert "Müller" in text and "ääkköset" in text


def test_TC_SEARCH_29_ascii_text_inside_binary_is_found_and_not_joined():
    raw = _random_bytes(512, seed=3)[:200] + b"\x00PATIENT-4711\x00" + b"\x01\x02ACC-99\x00"
    text = search_text(DataElement(0x00091010, "OB", raw))
    lines = text.split("\n")
    assert "PATIENT-4711" in lines and "ACC-99" in lines


# ── TC-SEARCH-30 .. 33 : the filter does not re-walk the tree per keystroke (audit P2 item 18)

def test_TC_SEARCH_30_keystrokes_in_quick_succession_filter_once(qtbot):
    win = DicomViewerApp()
    qtbot.addWidget(win)
    win.tag_tree.populate(_ds_with_needles())
    calls = []
    real = win.tag_tree.filter
    win.tag_tree.filter = lambda text, **k: (calls.append(text), real(text, **k))[1]

    for typed in ("f", "fi", "fin", "find"):
        win.filter_box.setText(typed)
    assert calls == []                              # still typing
    qtbot.waitUntil(lambda: calls == ["find"], timeout=2000)
    qtbot.wait(win.FILTER_DELAY_MS * 2)
    assert calls == ["find"]
    assert win.tag_tree.match_count == len(_NEEDLE_TAGS)


@pytest.mark.parametrize("step", ["return", "next_action", "previous_action"])
def test_TC_SEARCH_31_stepping_straight_after_typing_uses_what_was_typed(qtbot, step):
    """AC-041-12 — a step does not wait for the pause: it applies the typed
    filter first, so it lands on that filter's match, not the previous one's."""
    win = DicomViewerApp()
    qtbot.addWidget(win)
    win.tag_tree.populate(_ds_with_needles())
    win.filter_box.setText("findme-study")
    {"return": win.filter_box.returnPressed.emit,
     "next_action": win.next_match_action.trigger,
     "previous_action": win.prev_match_action.trigger}[step]()
    assert win.tag_tree.match_count == 1
    assert win.tag_tree.currentItem().text(0) == "(0008,1030)"


def test_TC_SEARCH_32_an_unchanged_filter_is_not_run_again():
    """A trailing space changes the field but not the filter (AC-014-9)."""
    tree = DicomTagTree()
    tree.populate(_ds_with_needles())
    tree.filter(NEEDLE)
    emitted = []
    tree.matches_changed.connect(lambda *a: emitted.append(a))
    tree.filter(NEEDLE + " ")
    assert emitted == []
    tree.reapply_filter()                           # an edit still re-runs it
    assert emitted == [(0, len(_NEEDLE_TAGS))]


def test_TC_SEARCH_33_typing_on_narrows_to_what_a_fresh_filter_shows():
    """Typing on to a query tests only the rows the shorter query matched;
    the rows shown, expanded and matched are those a fresh filter gives."""
    ds = ds_nested_sq(3)
    ds.Manufacturer = "FINDME-MAKER"
    ds.StudyDescription = "FINDME-STUDY"

    def state(tree):
        return ([(r.text(0), r.text(3), r.isHidden(), r.isExpanded()) for r in _all_rows(tree)],
                [m.text(0) for m in tree._matches])

    queries = ["f", "fi", "findme", "findme-s", "findme-st", "1", "12"]
    typed = DicomTagTree()
    typed.populate(ds)
    for query in queries:
        typed.filter(query)
        fresh = DicomTagTree()
        fresh.populate(ds)
        fresh.filter(query)
        assert state(typed)[1] == state(fresh)[1], query
        assert [row[:3] for row in state(typed)[0]] == [row[:3] for row in state(fresh)[0]], query
