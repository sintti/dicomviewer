"""Where a grayscale image's Modality LUT and VOI come from, and the VOI LUT.

The DICOM grayscale pipeline is stored values → Modality LUT (Rescale Slope
and Intercept) → VOI (a window, or a VOI LUT) → display. A classic image keeps
the attributes of both steps at the top level of the dataset. An enhanced
multi-frame image keeps them in its functional groups instead: the rescale in
the Pixel Value Transformation Sequence and the window, or the VOI LUT, in the
Frame VOI LUT Sequence, either once for every frame (the shared group) or for
each frame (the per-frame groups). :func:`modality_source` and
:func:`voi_source` find them in that order: the top level, the shared group,
then the first frame's group.

Only one VOI is used for every frame, the first frame's: a file whose frames
carry different windows is shown with the first frame's window throughout,
which the sliders then move for all of them.

Pure numpy and pydicom: no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pydicom.dataset import Dataset
from pydicom.multival import MultiValue

from dicomviewer.diagnostics import get_logger
from dicomviewer.render.pixmap import window_value

log = get_logger(__name__)

_RESCALE = ("RescaleSlope", "RescaleIntercept", "RescaleType")


def _first(sequence_holder, keyword):
    """The first item of *keyword*'s sequence in *sequence_holder*, or None."""
    try:
        items = getattr(sequence_holder, keyword, None)
        return items[0] if items else None
    except Exception:                   # noqa: BLE001 - an unreadable sequence is absent
        return None


def _functional_groups(ds, keyword):
    """*keyword*'s first item in the shared group, then in the first frame's."""
    for groups in ("SharedFunctionalGroupsSequence", "PerFrameFunctionalGroupsSequence"):
        group = _first(ds, groups)
        if group is not None:
            item = _first(group, keyword)
            if item is not None:
                yield item


def modality_source(ds):
    """What holds *ds*'s Modality LUT: *ds* itself, or a functional group's.

    The top level wins when it has a Modality LUT Sequence or a rescale;
    otherwise the Pixel Value Transformation Sequence (0028,9145) of the shared
    group, then of the first frame. Returned as a dataset that
    :func:`dicomviewer.render.pixmap.apply_rescale` reads as it reads a
    classic image's. With none of them, *ds*, which then leaves the values as
    they are.
    """
    if "ModalityLUTSequence" in ds or "RescaleSlope" in ds or "RescaleIntercept" in ds:
        return ds
    for item in _functional_groups(ds, "PixelValueTransformationSequence"):
        if "RescaleSlope" in item and "RescaleIntercept" in item:
            source = Dataset()
            for keyword in _RESCALE:
                if keyword in item:
                    setattr(source, keyword, getattr(item, keyword))
            return source
    return ds


@dataclass(frozen=True)
class VoiLut:
    """A VOI LUT: modality values in, display values from 0 to :attr:`top` out.

    Values below the first one mapped take the table's first entry, values
    past its last take the last entry (PS3.3 C.11.2.1.1).

    *mirror*, when set, is MONOCHROME1's: the frames reach the LUT already
    inverted (``mirror - value``, so that bright is high everywhere else in
    the viewer), so the LUT first undoes that to look up the stored value's
    modality value, and then inverts its own output (``top - entry``). The
    inversion that MONOCHROME1 asks for is so applied after the VOI LUT, as
    the standard's pipeline orders it, and not before.
    """

    first: int
    data: np.ndarray
    top: int
    mirror: float | None = None

    def apply(self, arr: np.ndarray) -> np.ndarray:
        """*arr* through the LUT, as int32 display values in 0 … :attr:`top`."""
        values = arr if self.mirror is None else self.mirror - arr
        if values.dtype.kind == "f":
            values = np.floor(np.nan_to_num(values))
        index = np.clip(values.astype(np.int64) - self.first, 0, len(self.data) - 1)
        out = self.data[index]
        if self.mirror is not None:
            out = self.top - out
        return out

    @property
    def window(self) -> tuple[float, float]:
        """The window that shows the LUT's whole output range, black to white."""
        return self.top / 2.0, float(max(self.top, 1))

    def mirrored(self, pivot: float) -> "VoiLut":
        return VoiLut(self.first, self.data, self.top, pivot)


def _lut_words(item, entries: int, bits: int, little_endian: bool) -> np.ndarray:
    data = item.LUTData
    if isinstance(data, (bytes, bytearray)):
        if bits <= 8 and len(data) == entries:
            return np.frombuffer(data, dtype=np.uint8).astype(np.int32)
        dtype = np.dtype("<u2" if little_endian else ">u2")
        return np.frombuffer(bytes(data[: len(data) // 2 * 2]), dtype=dtype).astype(np.int32)
    if isinstance(data, int):
        return np.array([data], dtype=np.int32)
    return np.asarray(list(data), dtype=np.int32)


def _little_endian(ds) -> bool:
    """Whether *ds*'s OW values are little endian: its transfer syntax's, else
    the encoding it was read with, else (a dataset made in memory) yes."""
    try:
        return bool(ds.file_meta.TransferSyntaxUID.is_little_endian)
    except Exception:                   # noqa: BLE001 - no or an unknown transfer syntax
        pass
    encoding = getattr(ds, "original_encoding", (None, None))
    return True if encoding[1] is None else bool(encoding[1])


def voi_lut(item, ds, frame=None) -> VoiLut | None:
    """The VOI LUT of a VOI LUT Sequence *item*, or None when it cannot be used.

    *frame*, a frame in modality units, decides whether a first value mapped
    of 32768 or more is negative: the descriptor's VR is US or SS by whether
    the values it maps are signed, and the file does not always say so.
    """
    try:
        entries, first, bits = (int(v) for v in item.LUTDescriptor)
        entries = entries or 65536
        data = _lut_words(item, entries, bits, _little_endian(ds))
    except Exception as e:              # noqa: BLE001 - a LUT that will not read
        log.warning("VOI LUT not used: %s: %s", type(e).__name__, e)
        return None
    if len(data) < entries:
        log.warning("VOI LUT not used: %d entries declared, %d present",
                    entries, len(data))
        return None
    data = data[:entries]
    signed = (getattr(ds, "PixelRepresentation", 0) == 1
              or (frame is not None and frame.size and float(frame.min()) < 0))
    if signed and first >= 32768:
        first -= 65536
    top = (1 << max(1, min(bits, 16))) - 1
    peak = int(data.max()) if data.size else 0
    # A descriptor that declares fewer bits than its entries use: the
    # entries are what is drawn, so they set the range.
    return VoiLut(first, data, max(top, peak))


@dataclass(frozen=True)
class Voi:
    """The VOI a file asks for: a window, a VOI LUT, or neither."""

    wc: float | None = None
    ww: float | None = None
    lut_item: object = None


def _voi_of(holder) -> Voi | None:
    try:
        wc = window_value(getattr(holder, "WindowCenter", None))
        ww = window_value(getattr(holder, "WindowWidth", None))
    except Exception:                   # noqa: BLE001 - an unreadable window is none
        wc = ww = None
    if wc is not None and ww is not None:
        return Voi(wc, ww)
    item = _first(holder, "VOILUTSequence")
    if item is not None and "LUTDescriptor" in item and "LUTData" in item:
        return Voi(lut_item=item)
    return None


def _voi_holder(ds):
    """Where :func:`voi_source` finds *ds*'s VOI: *ds*, a functional group's
    Frame VOI LUT item, or None when there is none."""
    if _voi_of(ds) is not None:
        return ds
    for item in _functional_groups(ds, "FrameVOILUTSequence"):
        if _voi_of(item) is not None:
            return item
    return None


def _numbers(value) -> list[float | None]:
    """Each value of a multi-valued window attribute, None where unusable."""
    if value is None:
        return []
    values = list(value) if isinstance(value, (MultiValue, list, tuple)) else [value]
    return [window_value(v) for v in values]


def _texts(value) -> list[str]:
    if value is None:
        return []
    values = list(value) if isinstance(value, (MultiValue, list, tuple)) else [value]
    return [str(v).strip() for v in values]


@dataclass(frozen=True)
class FileWindow:
    """One VOI a file offers: a window, or a VOI LUT item, with its name.

    *name* is the file's explanation of it, empty when it gives none.
    """

    name: str
    wc: float | None = None
    ww: float | None = None
    lut_item: object = None


def file_windows(ds) -> list[FileWindow]:
    """Every VOI *ds* offers, in its order: each Window Center and Width pair,
    then each usable VOI LUT Sequence item.

    Read from where :func:`voi_source` reads, so the first is the one an image
    opens with. A pair whose width is not a positive number is left out.
    """
    holder = _voi_holder(ds)
    if holder is None:
        return []
    found = []
    try:
        centres = _numbers(getattr(holder, "WindowCenter", None))
        widths = _numbers(getattr(holder, "WindowWidth", None))
        names = _texts(getattr(holder, "WindowCenterWidthExplanation", None))
    except Exception:                   # noqa: BLE001 - an unreadable window is none
        centres = widths = names = []
    for i, (wc, ww) in enumerate(zip(centres, widths)):
        if wc is not None and ww is not None and ww > 0:
            found.append(FileWindow(names[i] if i < len(names) else "", wc, ww))
    try:
        items = list(getattr(holder, "VOILUTSequence", None) or [])
    except Exception:                   # noqa: BLE001 - an unreadable sequence is absent
        items = []
    for item in items:
        if "LUTDescriptor" in item and "LUTData" in item:
            name = str(item.get("LUTExplanation", "") or "").strip()
            found.append(FileWindow(name, lut_item=item))
    return found


def voi_source(ds) -> Voi:
    """The VOI *ds* asks for, from the top level or else its functional groups.

    At each place a window is taken before a VOI LUT: the standard lets a
    viewer use either when both are there, and the window is the one the
    sliders can show as it was stored.
    """
    found = _voi_of(ds)
    if found is not None:
        return found
    for item in _functional_groups(ds, "FrameVOILUTSequence"):
        found = _voi_of(item)
        if found is not None:
            return found
    return Voi()
