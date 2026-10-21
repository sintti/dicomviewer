"""TEST_CASES §3.2 — Pure logic, sector detection (Unit).

``detect_rnfl`` / ``detect_macula`` take a ``pydicom.Dataset`` and return a
``SectorData`` or None. The cases below were written against the tuples those
functions returned before audit P3 item 23, and read them through the two
adapters ``rnfl`` and ``macula`` so each assertion is unchanged:

    rnfl   -> (vals, total, labels, desc, item_idx, json_keys) | 6*None
    macula -> (vals, total, desc, item_idx, labels)            | 5*None

Adversarial set — TC-RNFL-01..12, TC-MAC-01..11.
"""

from __future__ import annotations

import json

import pytest

import factory
from factory import (
    ds_topcon, topcon_seq, rnfl_item, macula_item, filler_item,
    rnfl_payload, macula_payload, RNFL_KEYS, RNFL_LABELS, MACULA_KEYS,
)
from dicomviewer.sectors.detection import SectorData, detect_macula, detect_rnfl


def rnfl(ds):
    found = detect_rnfl(ds)
    if found is None:
        return (None,) * 6
    return (found.values, found.total, found.labels, found.description,
            found.item_index, found.json_keys)


def macula(ds):
    found = detect_macula(ds)
    if found is None:
        return (None,) * 5
    return (found.values, found.total, found.description, found.item_index,
            found.json_keys)

_RNFL_DEFAULT = [float(30 + i * 2) for i in range(12)]
_MAC_DEFAULT = [float(250 + i * 5) for i in range(6)]


# ── _try_auto_rnfl() — SRS-030 ───────────────────────────────────────────────

def test_TC_RNFL_01_happy_path():
    """TC-RNFL-01 — well-formed TSNIT/RNFL item, 12 keys, JSON str (AC-030-1..4)."""
    vals, total, labels, desc, idx, keys = rnfl(ds_topcon("rnfl"))
    assert vals == _RNFL_DEFAULT
    assert labels == RNFL_LABELS
    assert keys == RNFL_KEYS
    assert idx is not None
    assert total == 95.0


def test_TC_RNFL_02_json_payload_as_bytes():
    """TC-RNFL-02 — bytes payload is decoded before json.loads (AC-030-2)."""
    vals, total, labels, desc, idx, keys = rnfl(ds_topcon("rnfl_bytes"))
    assert vals == _RNFL_DEFAULT
    assert keys == RNFL_KEYS


def test_TC_RNFL_03_na_marker_in_values_and_total():
    """TC-RNFL-03 — n/a marker in sector values and Total (AC-030-7/8)."""
    vals, total, labels, desc, idx, keys = rnfl(ds_topcon("na_values"))
    assert vals is not None
    assert vals[0] == "n/a"          # 12_S
    assert vals[6] == "n/a"          # 12_I
    assert total == "n/a"
    assert "Total: n/a" in desc


def test_TC_RNFL_04_missing_key_item_skipped():
    """TC-RNFL-04 — item missing one of the 12 keys is skipped; search continues (AC-030-9)."""
    vals, total, labels, desc, idx, keys = rnfl(ds_topcon("missing_key"))
    assert vals is not None
    assert idx == 1


def test_TC_RNFL_05_malformed_json_skipped():
    """TC-RNFL-05 — malformed JSON payload is skipped; search continues (AC-030-9)."""
    vals, total, labels, desc, idx, keys = rnfl(ds_topcon("bad_json"))
    assert vals is not None
    assert idx == 1


def test_TC_RNFL_06_no_private_sequence():
    """TC-RNFL-06 — no (3F93,101F) sequence at all → not found (AC-030-10)."""
    assert rnfl(ds_topcon("no_seq")) == (None,) * 6


def test_TC_RNFL_07_empty_private_sequence():
    """TC-RNFL-07 — empty (3F93,101F) sequence → not found (AC-030-10)."""
    assert rnfl(ds_topcon("empty_seq")) == (None,) * 6


def test_TC_RNFL_08_total_present_vs_absent():
    """TC-RNFL-08 — Total present vs absent (AC-030-8)."""
    _, total_with, _, desc_with, _, _ = rnfl(ds_topcon("rnfl"))
    assert total_with == 95.0
    assert "Total: 95" in desc_with

    ds = topcon_seq(rnfl_item(rnfl_payload(total=None)))
    _, total_without, _, desc_without, _, _ = rnfl(ds)
    assert total_without is None
    assert "Total" not in desc_without


def test_TC_RNFL_09_non_numeric_value_causes_skip():
    """TC-RNFL-09 — non-numeric, non-marker value causes item skip (AC-030-9)."""
    bad = rnfl_payload()
    bad["12_N"] = "bad"
    ds = topcon_seq(rnfl_item(bad), rnfl_item(rnfl_payload()))
    vals, total, labels, desc, idx, keys = rnfl(ds)
    assert vals is not None
    assert idx == 1


def test_TC_RNFL_10_clockwise_key_order_and_label_stripping():
    """TC-RNFL-10 — clockwise key order and label stripping (AC-030-4)."""
    ds = topcon_seq(rnfl_item(rnfl_payload(values=list(range(1, 13)))))
    vals, total, labels, desc, idx, keys = rnfl(ds)
    assert vals == [float(i) for i in range(1, 13)]
    assert labels == ["S", "SN", "NS", "N", "NI", "IN", "I", "IT", "TI", "T", "TS", "ST"]


def test_TC_RNFL_11_selection_discriminator():
    """TC-RNFL-11 — an item with 12 keys but wrong (3F93,1020/1021) marker is rejected (AC-030-1)."""
    # Variant A: decoy at index 0 (all 12 keys, marker OTHER/X), genuine at index 1.
    decoy = rnfl_item(rnfl_payload(values=[1.0] * 12), marker=("OTHER", "X"))
    genuine = rnfl_item(rnfl_payload(values=list(range(1, 13))))
    vals, total, labels, desc, idx, keys = rnfl(topcon_seq(decoy, genuine))
    assert idx == 1
    assert vals == [float(i) for i in range(1, 13)]

    # Variant B: only the non-TSNIT item — not used as a fallback.
    assert rnfl(topcon_seq(rnfl_item(marker=("OTHER", "X")))) == (None,) * 6


# ── _try_auto_macula() — SRS-031 ─────────────────────────────────────────────

def test_TC_MAC_01_happy_path_probe_item_2_first():
    """TC-MAC-01 — 6 keys, probe index 2 first (AC-031-1)."""
    vals, total, desc, idx, labels = macula(ds_topcon("macula"))
    assert vals == _MAC_DEFAULT
    assert labels == MACULA_KEYS
    assert idx == 2
    assert total == 280.0


def test_TC_MAC_02_json_payload_as_bytes():
    """TC-MAC-02 — bytes payload decoded before parse (AC-031-2)."""
    vals, total, desc, idx, labels = macula(ds_topcon("macula_bytes"))
    assert vals == _MAC_DEFAULT
    assert idx == 2


def test_TC_MAC_03_na_marker_in_values():
    """TC-MAC-03 — n/a marker in sector values (AC-031-5)."""
    vals, total, desc, idx, labels = macula(ds_topcon("na_values"))
    assert vals is not None
    assert vals[2] == "n/a"          # NI
    assert vals[5] == "n/a"          # TS
    assert all(v != "n/a" for i, v in enumerate(vals) if i not in (2, 5))


def test_TC_MAC_04_missing_key_item_skipped():
    """TC-MAC-04 — item missing one of the 6 keys is skipped; search continues (AC-031-9)."""
    vals, total, desc, idx, labels = macula(ds_topcon("missing_key"))
    assert vals is not None
    assert idx == 3


def test_TC_MAC_05_malformed_json_skipped():
    """TC-MAC-05 — malformed JSON is skipped; next valid item used (AC-031-9)."""
    ds = topcon_seq(filler_item(), filler_item(),
                    macula_item("{not valid json"), macula_item(macula_payload()))
    vals, total, desc, idx, labels = macula(ds)
    assert vals is not None
    assert idx == 3


def test_TC_MAC_06_absent_and_empty_sequence():
    """TC-MAC-06 — absent and empty (3F93,101F) sequence → not found (AC-031-10)."""
    assert macula(ds_topcon("no_seq")) == (None,) * 5
    assert macula(ds_topcon("empty_seq")) == (None,) * 5


def test_TC_MAC_07_total_present_absent_na():
    """TC-MAC-07 — Total present vs absent vs n/a (AC-031-7/8)."""
    _, total_with, desc_with, _, _ = macula(ds_topcon("macula"))
    assert total_with == 280.0
    assert "Total: 280" in desc_with

    _, total_without, desc_without, _, _ = macula(
        topcon_seq(filler_item(), filler_item(), macula_item(macula_payload(total=None))))
    assert total_without is None
    assert "Total" not in desc_without

    p = macula_payload()
    p["Total"] = "n/a"
    _, total_na, desc_na, _, _ = macula(
        topcon_seq(filler_item(), filler_item(), macula_item(p)))
    assert total_na == "n/a"
    assert "Total: n/a" in desc_na


def test_TC_MAC_08_layer_name_from_tag_default_when_absent():
    """TC-MAC-08 — layer name from (3F93,1021), default Macula6 when absent (AC-031-8)."""
    _, _, desc_named, _, _ = macula(
        topcon_seq(filler_item(), filler_item(), macula_item(layer="GCL+")))
    assert desc_named.startswith("GCL+")

    _, _, desc_default, _, _ = macula(
        topcon_seq(filler_item(), filler_item(), macula_item(include_layer=False)))
    assert desc_default.startswith("Macula6")


def test_TC_MAC_09_probe_order_item_2_wins_over_item_0():
    """TC-MAC-09 — item 2 wins over an equally valid item 0 (AC-031-1)."""
    ds = topcon_seq(
        macula_item(macula_payload(values=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0])),
        filler_item(),
        macula_item(macula_payload(values=[10.0, 11.0, 12.0, 13.0, 14.0, 15.0])),
    )
    vals, total, desc, idx, labels = macula(ds)
    assert idx == 2
    assert vals == [10.0, 11.0, 12.0, 13.0, 14.0, 15.0]


def test_TC_MAC_10_selection_is_key_based_only():
    """TC-MAC-10 — an index-2 item with a non-macula JSON object is not matched (AC-031-1)."""
    # Variant A: index-2 carries an RNFL 12_* object (omits all six macula
    # labels); the correct macula item is at index 3.
    ds_a = topcon_seq(filler_item(), filler_item(),
                      macula_item(rnfl_payload()), macula_item(macula_payload()))
    vals, total, desc, idx, labels = macula(ds_a)
    assert idx == 3
    assert vals == _MAC_DEFAULT

    # Variant B: the non-macula object is the only candidate → not found.
    ds_b = topcon_seq(filler_item(), filler_item(), macula_item(rnfl_payload()))
    assert macula(ds_b) == (None,) * 5


def test_topcon_fixture_non_macula_object_omits_a_macula_label():
    """Round 3 fixture guard for TC-MAC-10: the RNFL payload used as the decoy
    must omit at least one stripped macula label, else it would satisfy the
    all-keys-present gate and silently invert the test."""
    decoy_keys = set(rnfl_payload().keys())
    assert not set(MACULA_KEYS).issubset(decoy_keys)


# ── NUL padding — SRS-030 / SRS-031 ──────────────────────────────────────────

def _nul_padded(item):
    """*item* with its UN payload made odd-length and padded with NUL, as a writer pads it."""
    text = item[0x3F93, 0x1023].value.decode()
    if len(text) % 2 == 0:
        text += " "
    item[0x3F93, 0x1023].value = text.encode() + b"\x00"
    return item


def test_TC_RNFL_12_nul_padded_un_payload_is_detected():
    """TC-RNFL-12 — a NUL pad byte is not JSON, and must not cost the file its wheel."""
    vals, *_ = rnfl(topcon_seq(_nul_padded(rnfl_item(as_bytes=True))))
    assert vals == _RNFL_DEFAULT


def test_TC_MAC_11_nul_padded_un_payload_is_detected():
    """TC-MAC-11 — as TC-RNFL-12, for the macula payload."""
    vals, *_ = macula(topcon_seq(_nul_padded(macula_item(as_bytes=True))))
    assert vals == _MAC_DEFAULT



# ── TC-RNFL-13 / TC-MAC-12 : the result type (audit P3 item 23) ──────────────

def test_TC_RNFL_13_detection_returns_sector_data_or_none():
    found = detect_rnfl(ds_topcon("rnfl"))
    assert isinstance(found, SectorData)
    assert found.json_keys == RNFL_KEYS and found.labels == RNFL_LABELS
    assert len(found.values) == 12 and found.description.startswith("RNFL")
    assert detect_rnfl(ds_topcon("no_seq")) is None
    assert detect_rnfl(ds_topcon("empty_seq")) is None


def test_TC_MAC_12_detection_returns_sector_data_or_none():
    found = detect_macula(ds_topcon("macula"))
    assert isinstance(found, SectorData)
    assert found.json_keys == found.labels == MACULA_KEYS
    assert len(found.values) == 6
    assert detect_macula(ds_topcon("no_seq")) is None
