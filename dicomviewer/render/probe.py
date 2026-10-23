"""The pixel probe's readings (D4, SRS-077): what one pixel holds and shows.

:func:`dicomviewer.ui.image_panel.prepare_image` keeps a :class:`ProbeInfo`
with the frames it decodes: how the stored values became the ones in the
frames. :func:`read_pixel` then reads a pixel back through it, the stored
value, its rescaled value and the grey it is drawn in, or its colour, from the
same frames and by the same arithmetic the image is drawn with, so that the
probe is also a check that the windowing is right.

Pure numpy: no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from dicomviewer.core.window_presets import number
from dicomviewer.render.pixmap import window_pixels

GREY, COLOUR, PALETTE = "grey", "colour", "palette"


@dataclass(frozen=True)
class ProbeInfo:
    """How an image's frames were made from its stored values.

    *slope* and *intercept* are the rescale applied, 1 and 0 when none was;
    with a Modality LUT Sequence instead, or palette colour, the stored values
    cannot be worked back from the frames, and *stored_frames* keeps them.
    *mono1_pivot* is MONOCHROME1's: the frames hold ``pivot - value``.
    """

    kind: str = GREY
    slope: float = 1.0
    intercept: float = 0.0
    #: Whether the rescaled value is shown: slope not 1 or intercept not 0,
    #: or a Modality LUT.
    rescaled: bool = False
    #: What the rescaled value is called: HU for CT, else the Rescale Type,
    #: else "Rescaled".
    rescale_label: str = "Rescaled"
    mono1_pivot: float | None = None
    #: Whether the stored values are whole numbers (not float pixel data).
    integer: bool = True
    stored_frames: tuple | None = None


@dataclass(frozen=True)
class PixelReading:
    """One pixel, as the probe says it. Column and row are of the stored
    frame, from 0, whatever the view's rotation, flip and zoom."""

    x: int
    y: int
    frame: int = 0
    frames: int = 1
    stored: float | None = None
    rescaled: float | None = None
    rescale_label: str = ""
    shown: int | None = None
    rgb: tuple[int, int, int] | None = None

    def parts(self) -> list[tuple[str, str]]:
        """(label, value) in the design's order."""
        parts = [("x", str(self.x)), ("y", str(self.y))]
        if self.frames > 1:
            parts.append(("Frame", f"{self.frame + 1}/{self.frames}"))
        if self.stored is not None:
            parts.append(("Stored", number(self.stored)))
        if self.rescaled is not None:
            parts.append((self.rescale_label, number(self.rescaled)))
        if self.shown is not None:
            parts.append(("Shown", str(self.shown)))
        if self.rgb is not None:
            parts += [("R", str(self.rgb[0])), ("G", str(self.rgb[1])), ("B", str(self.rgb[2]))]
        return parts

    def text(self) -> str:
        return "  ".join(f"{label} {value}" for label, value in self.parts())


def rescale_label(modality: str, rescale_type: str) -> str:
    if modality == "CT":
        return "HU"
    return rescale_type or "Rescaled"


def read_pixel(info: ProbeInfo, frames, index: int, x: int, y: int,
               wc: float, ww: float, voi=None, inverted: bool = False) -> PixelReading:
    """Pixel (*x*, *y*) of frame *index*, as shown with the window *wc*,
    *ww* over *voi*, and the view's inversion if *inverted*."""
    frame = frames[index]
    value = frame[y:y + 1, x:x + 1]
    stored = None
    if info.stored_frames is not None:
        stored = float(np.asarray(info.stored_frames[index])[y, x])
    if info.kind != GREY:
        rgb = tuple(int(c) for c in np.asarray(frame[y, x]).reshape(-1)[:3])
        if inverted:
            rgb = tuple(255 - c for c in rgb)
        return PixelReading(x, y, index, len(frames), stored=stored, rgb=rgb)
    held = float(value[0, 0])
    modality_value = held if info.mono1_pivot is None else info.mono1_pivot - held
    if stored is None:
        stored = (modality_value - info.intercept) / info.slope
        if info.integer:
            stored = float(round(stored))
    shown = int(window_pixels(value, wc, ww, voi)[0, 0])
    if inverted:
        shown = 255 - shown
    return PixelReading(
        x, y, index, len(frames), stored=stored,
        rescaled=modality_value if info.rescaled else None,
        rescale_label=info.rescale_label if info.rescaled else "", shown=shown)
