"""Auto-detection of Topcon sector data inside the private (3F93,101F)
sequence.

Pure inspection of a dataset: no Qt, no widget state, so the heuristics can
be exercised directly against a dataset fixture.
"""

from dicomviewer.core.values import _is_na, _parse_sector_value
from dicomviewer.sectors.payload import decode_payload
from dicomviewer.sectors.widgets import Macula6Widget


def _try_auto_macula(ds):
    """
    Scan (3F93,101F) items for Macula6 JSON.
    Returns (vals, total, desc, item_idx, json_keys) or 5×None.
    """
    try:
        seq_elem = ds[0x3F93, 0x101F]
    except (KeyError, TypeError):
        return None, None, None, None, None

    seq = seq_elem.value
    if not seq:
        return None, None, None, None, None

    labels = Macula6Widget.LABELS   # ["S","NS","NI","I","TI","TS"]
    idxs = [2] + [i for i in range(len(seq)) if i != 2]

    for idx in idxs:
        if idx >= len(seq):
            continue
        item = seq[idx]
        try:
            json_elem = item[0x3F93, 0x1023]
        except (KeyError, TypeError):
            continue
        try:
            data = decode_payload(json_elem.value)
        except Exception:
            continue
        # Valid JSON need not be an object: a bare number or string is not
        # sector data, and `in` on a number raises.
        if not isinstance(data, dict) or not all(k in data for k in labels):
            continue

        try:
            vals = [_parse_sector_value(data[k]) for k in labels]
            total_raw = data.get("Total")
            total = _parse_sector_value(total_raw) if total_raw is not None else None
        except (ValueError, TypeError):
            continue
        try:
            layer = str(item[0x3F93, 0x1021].value).strip()
        except (KeyError, TypeError):
            layer = "Macula6"
        if total is None:
            total_str = ""
        elif _is_na(total):
            total_str = "  ·  Total: n/a"
        else:
            total_str = f"  ·  Total: {total:.0f} µm"
        return vals, total, f"{layer}{total_str}", idx, labels

    return None, None, None, None, None

def _try_auto_rnfl(ds):
    """
    Read RNFL-12 sectors from the TSNIT/RNFL item in (3F93,101F).
    Returns (vals, total, display_labels, desc, item_idx, json_keys) or 6×None.
    """
    KEYS_CW = [
        "12_S", "12_SN", "12_NS", "12_N", "12_NI", "12_IN",
        "12_I", "12_IT", "12_TI", "12_T", "12_TS", "12_ST",
    ]
    LABELS = [k.replace("12_", "") for k in KEYS_CW]

    try:
        seq_elem = ds[0x3F93, 0x101F]
    except (KeyError, TypeError):
        return None, None, None, None, None, None

    seq = seq_elem.value
    if not seq:
        return None, None, None, None, None, None

    for idx in range(len(seq)):
        item = seq[idx]
        try:
            t1020 = str(item[0x3F93, 0x1020].value).strip()
            t1021 = str(item[0x3F93, 0x1021].value).strip()
        except (KeyError, TypeError):
            continue
        if t1020 != "TSNIT" or t1021 != "RNFL":
            continue
        try:
            json_elem = item[0x3F93, 0x1023]
        except (KeyError, TypeError):
            continue
        try:
            data = decode_payload(json_elem.value)
        except Exception:
            continue
        if not isinstance(data, dict) or not all(k in data for k in KEYS_CW):
            continue

        try:
            vals = [_parse_sector_value(data[k]) for k in KEYS_CW]
            total_raw = data.get("Total")
            total = _parse_sector_value(total_raw) if total_raw is not None else None
        except (ValueError, TypeError):
            continue
        if total is None:
            total_str = ""
        elif _is_na(total):
            total_str = "  ·  Total: n/a"
        else:
            total_str = f"  ·  Total: {total:.0f} µm"
        return vals, total, LABELS, f"RNFL{total_str}", idx, KEYS_CW

    return None, None, None, None, None, None
