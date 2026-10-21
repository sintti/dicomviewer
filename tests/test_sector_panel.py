"""TEST_CASES §3.8 — SectorPanel (Widget).

Headless QApplication. ``SectorPanel`` is constructed standalone and its methods
are driven directly. ``QInputDialog.getText`` / ``QMessageBox.warning`` are
monkeypatched; ``data_modified`` is connected to a spy.

TC-SPANEL-01 .. TC-SPANEL-16.
"""

from __future__ import annotations

import json

import pytest
from PyQt6.QtWidgets import QInputDialog

from dicomviewer.sectors import panel as panelmod
from dicomviewer.sectors.panel import SectorPanel
from factory import (
    RNFL_KEYS,
    ds_min,
    ds_topcon,
    filler_item,
    macula_item,
    macula_payload,
    rnfl_item,
    rnfl_payload,
    topcon_seq,
)

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

def _populated(widget):
    return any(v is not None for v in widget._values)


def _panel(qtbot):
    p = SectorPanel()
    qtbot.addWidget(p)
    return p


def _mod_spy(panel):
    calls = []
    panel.data_modified.connect(lambda: calls.append(1))
    return calls


def _rnfl_ds(total=95.0, values=None):
    return topcon_seq(filler_item(), rnfl_item(rnfl_payload(values=values, total=total)))


def _json_of(panel, item_idx):
    elem = panel._dataset[0x3F93, 0x101F].value[item_idx][0x3F93, 0x1023]
    raw = elem.value
    return json.loads(raw if isinstance(raw, str) else raw.decode().rstrip("\x00"))


# ── TC-SPANEL-01 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_01_load_dataset_both_wheels_independent(qtbot):
    p = _panel(qtbot)

    assert p.load_dataset(ds_topcon("both")) is True
    assert _populated(p._rnfl_widget) and _populated(p._macula_widget)

    assert p.load_dataset(ds_topcon("rnfl")) is True
    assert _populated(p._rnfl_widget) and not _populated(p._macula_widget)

    assert p.load_dataset(ds_topcon("macula")) is True
    assert _populated(p._macula_widget) and not _populated(p._rnfl_widget)


# ── TC-SPANEL-02 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_02_no_data_clears_both_returns_false(qtbot):
    p = _panel(qtbot)
    assert p.load_dataset(ds_min()) is False
    assert not _populated(p._rnfl_widget)
    assert not _populated(p._macula_widget)
    assert p._rnfl_info.text() == ""
    assert p._macula_info.text() == ""


# ── TC-SPANEL-03 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_03_new_load_clears_wheels_totals_captions(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_topcon("both"))
    p.load_dataset(ds_min())
    assert not _populated(p._rnfl_widget) and not _populated(p._macula_widget)
    assert p._rnfl_widget._total is None and p._macula_widget._total is None
    assert p._rnfl_info.text() == "" and p._macula_info.text() == ""
    assert p._rnfl_item_idx is None and p._rnfl_json_keys == []
    assert p._macula_item_idx is None and p._macula_json_keys == []


# ── TC-SPANEL-04 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_04_numeric_entry_updates_display_and_json(qtbot, qid):
    qid("88", True)
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    spy = _mod_spy(p)
    ridx = p._rnfl_item_idx

    p._on_rnfl_sector_clicked(3)                 # label "N" -> key 12_N

    assert p._rnfl_widget._values[3] == 88.0
    assert float(_json_of(p, ridx)["12_N"]) == 88.0
    assert spy == [1]


# ── TC-SPANEL-05 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_05_na_entry_written_as_marker(qtbot, qid):
    qid("n/a", True)
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    ridx = p._rnfl_item_idx

    p._on_rnfl_sector_clicked(0)                 # key 12_S

    assert p._rnfl_widget._values[0] == "n/a"
    assert _json_of(p, ridx)["12_S"] == "n/a"


# ── TC-SPANEL-06 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_06_invalid_entry_warns_no_write(qtbot, qid, qmb):
    qid("eight", True)
    calls = qmb()
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    spy = _mod_spy(p)
    ridx = p._rnfl_item_idx
    before = _json_of(p, ridx)["12_SN"]
    before_val = p._rnfl_widget._values[1]

    p._on_rnfl_sector_clicked(1)

    assert calls and calls[-1][0] == "warning"
    assert calls[-1][1][2] == "Please enter a number or n/a."
    assert p._rnfl_widget._values[1] == before_val
    assert _json_of(p, ridx)["12_SN"] == before
    assert spy == []


# ── TC-SPANEL-07 ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,ok", [("", False), ("", True)])
def test_TC_SPANEL_07_cancel_or_empty_no_change(qtbot, qid, text, ok):
    qid(text, ok)
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    spy = _mod_spy(p)
    ridx = p._rnfl_item_idx
    before = _json_of(p, ridx)["12_NS"]
    before_val = p._rnfl_widget._values[2]

    p._on_rnfl_sector_clicked(2)

    assert p._rnfl_widget._values[2] == before_val
    assert _json_of(p, ridx)["12_NS"] == before
    assert spy == []


# ── TC-SPANEL-08 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_08_prompt_title_and_prefilled_value(qtbot, monkeypatch):
    captured = []
    monkeypatch.setattr(
        QInputDialog, "getText",
        staticmethod(lambda *a, **k: (captured.append((a, k)), ("", False))[1]),
    )
    vals = [30.0, 32.0, 34.0, 36.0, 72.5, "n/a", 40.0, 42.0, 44.0, 46.0, 48.0, 50.0]
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds(values=vals))
    # Sector 6 "unset": the normal detection path never yields None, but AC-032-4
    # specifies the empty-default branch of current_str, so force it here.
    forced = list(p._rnfl_widget._values)
    forced[6] = None
    p._rnfl_widget.set_values(forced)

    for idx in (4, 5, 6):
        p._on_rnfl_sector_clicked(idx)

    assert captured[0][0][1] == "Edit NI"          # sector 4 label
    assert captured[0][1]["text"] == "72.50"       # 2 dp
    assert captured[1][1]["text"] == "n/a"         # marker
    assert captured[2][1]["text"] == ""            # unset -> empty


# ── TC-SPANEL-09 ─────────────────────────────────────────

def test_TC_SPANEL_09_wheel_without_tag_is_not_silent(qtbot, qid, qmb):
    qid("77", True)
    calls = qmb()
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    spy = _mod_spy(p)
    p._rnfl_item_idx = None                      # detection result missing the tag
    p._rnfl_json_keys = []
    before = p._rnfl_widget._values[2]

    p._on_rnfl_sector_clicked(2)

    assert p._rnfl_widget._values[2] == before   # target: sector not repainted
    assert calls and calls[-1][0] in ("warning", "information")
    assert spy == []


# ── TC-SPANEL-13 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_13_writeback_failure_shows_save_failed_warning(qtbot, qid, qmb, monkeypatch):
    qid("81", True)
    calls = qmb()
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())

    def boom(*a, **k):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(panelmod, "encode_payload", boom)
    p._on_rnfl_sector_clicked(7)

    warns = [c for c in calls if c[0] == "warning"]
    assert len(warns) == 1
    assert warns[0][1][1] == "Save Failed"
    assert "disk on fire" in warns[0][1][2]


# ── TC-SPANEL-10 ─────────────────────────────────────────

@pytest.mark.medical_correctness
def test_TC_SPANEL_10_writeback_failure_leaves_wheel_consistent(qtbot, qid, qmb, monkeypatch):
    qid("81", True)
    qmb()
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    ridx = p._rnfl_item_idx
    old_json = _json_of(p, ridx)["12_IT"]        # sector 7 key

    monkeypatch.setattr(panelmod, "encode_payload",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no write")))
    p._on_rnfl_sector_clicked(7)

    assert _json_of(p, ridx)["12_IT"] == old_json
    assert p._rnfl_widget._values[7] != 81.0     # target: not repainted on failure


# ── TC-SPANEL-11 ────────────────────────────────────────

@pytest.mark.medical_correctness
def test_TC_SPANEL_11_payload_type_round_tripped(qtbot, qid):
    qid("80", True)
    p = _panel(qtbot)
    p.load_dataset(ds_topcon("un_vr"))
    ridx = p._rnfl_item_idx
    elem = p._dataset[0x3F93, 0x101F].value[ridx][0x3F93, 0x1023]
    assert isinstance(elem.value, bytes)         # precondition

    p._on_rnfl_sector_clicked(0)

    assert isinstance(elem.value, bytes)         # target: type preserved


# ── TC-SPANEL-12 ─────────────────────────────────────────────────────────────

def test_TC_SPANEL_12_total_not_recomputed_on_sector_edit(qtbot, qid):
    qid("10", True)
    p = _panel(qtbot)
    p.load_dataset(topcon_seq(rnfl_item(rnfl_payload(total=900))))
    caption_before = p._rnfl_info.text()
    assert caption_before == "RNFL  ·  Total: 900 µm"

    p._on_rnfl_sector_clicked(5)                 # edit to a wildly different value

    assert p._rnfl_info.text() == caption_before
    assert p._rnfl_widget._total == 900


# ── TC-SPANEL-14 ─────────────────────────────────────────────────────────────

@pytest.mark.medical_correctness
def test_TC_SPANEL_14_writeback_keeps_the_devices_value_type(qtbot, qid):
    """A number replaces a number, and text replaces text where the device wrote text."""
    qid("88", True)
    p = _panel(qtbot)
    p.load_dataset(_rnfl_ds())
    ridx = p._rnfl_item_idx
    p._on_rnfl_sector_clicked(3)                 # key 12_N, a JSON number
    stored = _json_of(p, ridx)["12_N"]
    assert stored == 88.0 and isinstance(stored, float)

    as_text = {k: str(v) for k, v in rnfl_payload().items()}
    p.load_dataset(topcon_seq(rnfl_item(as_text)))
    p._on_rnfl_sector_clicked(3)
    assert _json_of(p, p._rnfl_item_idx)["12_N"] == "88.0"


# ── TC-SPANEL-15 ─────────────────────────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.parametrize("entry", ["8", "88"])
def test_TC_SPANEL_15_un_payload_written_back_at_even_length(qtbot, qid, entry):
    """DICOM values have even length, and pydicom does not pad a UN value itself."""
    qid(entry, True)
    p = _panel(qtbot)
    p.load_dataset(topcon_seq(rnfl_item(as_bytes=True)))
    p._on_rnfl_sector_clicked(3)

    raw = p._dataset[0x3F93, 0x101F].value[p._rnfl_item_idx][0x3F93, 0x1023].value
    assert isinstance(raw, bytes)
    assert len(raw) % 2 == 0
    assert json.loads(raw)["12_N"] == float(entry)


# ── TC-SPANEL-16 ─────────────────────────────────────────────────────────────

@pytest.mark.medical_correctness
def test_TC_SPANEL_16_nul_padded_un_payload_is_read_and_written(qtbot, qid):
    """A writer pads an odd-length UN value with NUL, which plain json.loads rejects."""
    qid("88", True)
    text = json.dumps(rnfl_payload())
    if len(text) % 2 == 0:
        text += " "                              # make the JSON itself odd-length
    item = rnfl_item(as_bytes=True)
    item[0x3F93, 0x1023].value = text.encode() + b"\x00"
    p = _panel(qtbot)

    assert p.load_dataset(topcon_seq(item)) is True
    assert p._rnfl_widget._values[0] is not None
    p._on_rnfl_sector_clicked(3)
    assert _json_of(p, p._rnfl_item_idx)["12_N"] == 88.0
    assert set(RNFL_KEYS) <= set(_json_of(p, p._rnfl_item_idx))
