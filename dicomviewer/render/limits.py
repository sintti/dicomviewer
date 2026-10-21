"""Limits on what an untrusted file may make the viewer decode.

Pure: no Qt. A file's header says how large its pixel data is before any of
it is decoded, and pydicom allocates whatever Rows x Columns x frames the
header declares. A few hundred bytes of crafted header can therefore ask for
tens of gigabytes, so the declared size is checked first.
"""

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


def _gib(size: int) -> str:
    return f"{size / (1 << 30):,.1f} GB"
