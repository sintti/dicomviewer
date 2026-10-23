# SRS-071 — Show a grayscale image through its VOI LUT, and at actual size

| Field | Value |
|---|---|
| **ID** | SRS-071 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/render/voi.py`, `dicomviewer/render/pixmap.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall show a grayscale image through the VOI LUT the file
carries when it carries no window, with the window controls then working
over the LUT's output; shall read an enhanced multi-frame image's rescale and
VOI from its functional groups when the top level has none; shall apply
MONOCHROME1's inversion after the VOI LUT; and shall offer View commands that
show the active slot's image at actual size, one image pixel to one screen
point, and fitted to the window.

## Rationale

Feature idea 17's first part (improvements backlog R4, *17a*). A reader
trusts an image only when it is drawn the way the file asks, and the file
can ask in three ways the viewer did not honour:

**A VOI LUT.** Some modalities (CR, DX, MG among them) store the
presentation as a lookup table, VOI LUT Sequence (0028,3010), rather than a
window. Shown without it, the image is windowed over its raw range and looks
flat. Per PS3.3 C.11.2 the table maps modality values (after the rescale) to
display values; values below its first mapped value take its first entry and
values past its end its last. The sliders then window the table's output,
and the default window spans that output, `0` to `2^bits − 1`, black to
white, which is what the table asks for. The table is folded into the
renderer's code table, so it costs nothing per pixel on integer frames of
up to 16 bits, and is applied pixel by pixel otherwise. The frames
themselves stay in modality units, which is what the pixel probe (D4) reads.

**Which, when both.** A file with a window and a VOI LUT is shown with the
window; the standard lets a viewer use either, and the window is the one the
sliders show as stored.

**MONOCHROME1.** The viewer inverts MONOCHROME1 frames so that bright means
high throughout, and reflects a stored window through the same pivot
(SRS-024). A VOI LUT cannot be reflected that way when it is not a straight
line: the standard's order is VOI LUT, then the inversion. So the LUT looks
each value up as stored and its output is then inverted (`top − entry`).
With a curved table the other order gives a different image.

**Enhanced multi-frame.** An enhanced image keeps its rescale in the Pixel
Value Transformation Sequence (0028,9145) and its window or VOI LUT in the
Frame VOI LUT Sequence (0028,9132), of the shared functional group or of
each frame's. Read only at the top level, an enhanced CT was drawn in stored
values with no window. They are read from the top level, then the shared
group, then the first frame's group. One rescale and one VOI are used for
every frame, the first frame's; a file whose frames differ is shown with the
first frame's throughout, and the sliders move it for all of them.

**Reading the table.** LUT Descriptor (0028,3002) gives the entries (0
meaning 65,536), the first value mapped, and the bits. The first value is US
or SS by whether the values it maps are signed, which a file does not always
say: one of 32,768 or more is taken as negative when Pixel Representation is
signed or the modality values go below zero (a CT with intercept −1024).
LUT Data (0028,3006) is read as US values or OW words. A table with fewer
entries than it declares is not used: the image is shown with its own
range, and the log says why. A table whose entries exceed its declared bits
has its range set by its entries.

**Actual size.** Fitting (SRS-028) hides how large an image is; a reader
checking detail, or comparing two files, wants one image pixel to one screen
pixel. **View › Actual Size** (Ctrl+1, ⌘1 on macOS) shows the active slot's
image so, and **View › Fit to Window** (Ctrl+0) goes back; the shortcuts are
the image editors'. Actual size holds as the panel resizes. It is in screen
points, as every other size the viewer draws is, so on a high-density
display each image pixel covers the screen's two or three pixels a point.
The image is drawn unscaled, never resampled between two pixels. From actual
size the zoom tool zooms on from where it is, even below the fitted size or
above 16 times it, which the zoom tool alone does not reach (SRS-059). No
tool rail button is added.

**Deliberately excluded:** VOI LUT Function (0028,1056) SIGMOID; the
choice between several windows or LUTs (presets are D4); a VOI LUT Sequence
per frame applied frame by frame; the Modality LUT Sequence of a functional
group; Presentation LUT Sequence and Softcopy Presentation States.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-071-1 | A grayscale image with a VOI LUT Sequence and no window is shown through the first item's table: each modality value takes its entry, values below the first mapped take entry 0, values past the last take the last entry. The bytes are the same whether the table is folded into the window's code table or applied to each pixel. |
| AC-071-2 | Its default window spans the table's output range, and the window controls and Reset work over that output. A file with both a window and a VOI LUT is shown with the window. |
| AC-071-3 | For MONOCHROME1 the VOI LUT is applied to the values as stored and its output then inverted; a stored window is still reflected as before (SRS-024). |
| AC-071-4 | With no rescale at the top level, the Rescale Slope and Intercept of the Pixel Value Transformation Sequence are applied, from the shared functional group or else the first frame's. With no window or VOI LUT at the top level, the Frame VOI LUT Sequence's window or VOI LUT Sequence is used, from the shared group or else the first frame's. The top level is read first, and at each place a window before a VOI LUT. |
| AC-071-5 | A first value mapped of 32,768 or more is negative when Pixel Representation is signed or the modality values go below zero. LUT Data is read as US values or as OW words. A table with fewer entries than declared is not used, and a warning is logged. |
| AC-071-6 | **View › Actual Size** shows the active slot's image one image pixel to one screen point, unscaled, and keeps it so as the panel resizes; **View › Fit to Window** fits it again. The zoom tool zooms on from actual size, below the fitted size or above 16 times it if that is where it is; Reset and a new file leave actual size. |
| AC-071-7 | The View menu carries Fit to Window with Ctrl+0 and Actual Size with Ctrl+1. |

## Traceability

- Verified by `tests/test_voi_lut.py`, `TC-VOI-01` … `TC-VOI-14` with lettered
  variants, each citing the criterion it covers. As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- Where the rescale and VOI are found, and the table: `dicomviewer.render.voi`
  (`modality_source`, `voi_source`, `voi_lut`, `VoiLut`), free of Qt.
- The renderer: `window_to_uint8`, `array_to_qimage` and `FramePixmaps` take
  the table; `prepare_image` builds it and `PreparedImage.voi` carries it to
  the panel, whose frame export (SRS-045) renders through it too.
- Actual size: `DicomImagePanel.show_actual_size`, `fit_to_window`,
  `actual_size`; the commands are `DicomViewerApp.actual_size_action` and
  `fit_action`.

## Notes

Amends SRS-026 (the default window of a file with a VOI LUT), SRS-028 (an
image can be shown at actual size instead of fitted) and SRS-059 (the zoom
range from actual size). Feature idea 17's pixel probe and named presets are
D4, [SRS-077](SRS-077-pixel-probe-and-window-presets.md), which amends this
one: every window and VOI LUT the file gives is offered, not only the first.
