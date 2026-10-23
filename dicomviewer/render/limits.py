"""Limits on what an untrusted file may make the viewer decode.

Pure: no Qt. A file's header says how large its pixel data is before any of
it is decoded, and pydicom allocates whatever Rows x Columns x frames the
header declares. A few hundred bytes of crafted header can therefore ask for
tens of gigabytes, so the declared size is checked first.
"""

from dicomviewer.compat import get_expected_length

#: The most decoded pixel data one file may ask for. Windowing then works on
#: a float copy of up to four times this (16-bit data rescaled to float64),
#: so this keeps a large but real series -- about 2,000 frames of 512 x 512
#: CT -- openable while refusing what no workstation could hold.
MAX_DECODED_BYTES = 1 << 30

_PIXEL_KEYWORDS = ("PixelData", "FloatPixelData", "DoubleFloatPixelData")


def _declared_int(ds, keyword: str, default: int | None = None) -> int | None:
    try:
        value = getattr(ds, keyword, default)
        return default if value in (None, "") else int(value)
    except (TypeError, ValueError):
        return default


def declared_pixel_bytes(ds) -> int | None:
    """The size the pixel data decodes to, from the header alone.

    None when Rows or Columns is missing or unreadable: there is nothing to
    check, and decoding reports the problem itself.
    """
    rows = _declared_int(ds, "Rows")
    columns = _declared_int(ds, "Columns")
    if rows is None or columns is None:
        return None
    frames = _declared_int(ds, "NumberOfFrames", 1)
    samples = _declared_int(ds, "SamplesPerPixel", 1)
    bits = _declared_int(ds, "BitsAllocated", 8)
    # Single-bit data decodes to one byte per pixel; anything else to whole
    # bytes per sample. A non-positive count is not a size, so treat it as 1.
    sample_bytes = max(1, -(-max(bits, 1) // 8))
    return (max(rows, 0) * max(columns, 0) * max(frames, 1)
            * max(samples, 1) * sample_bytes)


def pixel_size_refusal(ds) -> str | None:
    """Why the pixel data should not be decoded, or None if it may be."""
    if not any(hasattr(ds, keyword) for keyword in _PIXEL_KEYWORDS):
        return None         # nothing will be decoded; decoding says so itself
    size = declared_pixel_bytes(ds)
    if size is None or size <= MAX_DECODED_BYTES:
        return None
    frames = _declared_int(ds, "NumberOfFrames", 1)
    shape = f"{_declared_int(ds, 'Columns'):,} × {_declared_int(ds, 'Rows'):,}"
    if frames and frames > 1:
        shape += f" × {frames:,} frames"
    return (f"This image declares {shape}, {_gib(size)} decoded — more than "
            f"the {_gib(MAX_DECODED_BYTES)} this viewer decodes. "
            "The tags are shown; the image is not.")


def incomplete_refusal(ds) -> str | None:
    """Why the pixel data is not shown because part of it is missing, or None.

    A file cut short, by a copy or a transfer that stopped, can still be
    read: its last element just ends early. Uncompressed pixel data shorter
    than the header describes would draw as part of an image, or fail with
    a message about the header; this says what is wrong instead. Compressed
    data is left to its decoder, which fails on a cut-off frame.
    """
    try:
        syntax = ds.file_meta.TransferSyntaxUID
        if "PixelData" not in ds or syntax.is_compressed:
            return None
        expected = get_expected_length(ds, "bytes")
        held = len(ds.PixelData)
    except Exception:           # nothing to check against; decoding says why
        return None
    if held >= expected:
        return None
    return (f"This image is incomplete: the file holds {held:,} bytes of pixel "
            f"data where its header describes {expected:,}, so part of it is "
            "missing. The tags are shown; the image is not.")


def _gib(size: int) -> str:
    return f"{size / (1 << 30):,.1f} GB"
