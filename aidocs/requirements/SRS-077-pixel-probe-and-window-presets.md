# SRS-077 — Probe the pixel under the pointer, and window by named presets

| Field | Value |
|---|---|
| **ID** | SRS-077 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/render/probe.py`, `dicomviewer/core/window_presets.py`, `dicomviewer/render/voi.py`, `dicomviewer/render/pixmap.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/ui/window_presets_dialog.py`, `dicomviewer/ui/tool_rail.py`, `dicomviewer/app/viewing.py`, `dicomviewer/app/settings.py`, `dicomviewer/app/settings_store.py` |
| **Status** | Implemented |

## Requirement

The system shall show in the status bar what the pixel under the pointer
holds and is shown as, read through the same pipeline the image is drawn
with; and shall offer, for each slot's greyscale image, a list of named
window presets (the file's own windows and VOI LUTs, a built-in group for
the modality, the user's own, and the full pixel range) from a combo beside
the window controls, a menu on the Window/Level tool, the View menu and the
keys 1 to 9 and 0, with the user's presets saved, edited, reordered and
removed, and the built-in ones hidden, from the Settings window.

## Rationale

Improvements backlog R10, feature idea 17b, design D4
([`../design/improvements/D4-pixel-probe-and-presets.md`](../design/improvements/D4-pixel-probe-and-presets.md)),
on top of SRS-071 (17a). A reader who cannot see the value under the
pointer cannot check a window, and a reader who must drag to a lung window
every time will not. The probe also checks the pipeline: its Shown value is
worked out by the arithmetic that draws the image, value by value.

**The probe.** A status bar item left of the problem counts, in mono digits,
labels quieter than the values. Over a pixel of any slot, whatever the tool,
without a click, it says, in order: the slot letter (two slots or more);
`x` and `y`, the stored frame's column and row from 0, whatever the
rotation, flip, zoom and pan; `Frame i/n` for a multi-frame image; `Stored`,
the stored value, sign extended; the rescaled value when the slope is not 1
or the intercept not 0, or a Modality LUT applies, labelled `HU` for CT, else
by Rescale Type (or Modality LUT Type), else `Rescaled`; and `Shown`, the
grey 0 to 255 after the VOI LUT, the window and the view's inversion. A
colour image says `R G B` as drawn instead; palette colour says `Stored`, the
index, then `R G B`. Off the pixels it is blank and keeps its width. When the
status bar is short of room, the open file's path gives way instead, cut in
the middle with the whole of it in its tooltip, so the probe (and the items
right of it) keep their width down to the window's smallest. The file's size
and tag count after the path stay whole while there is room for them; with
none, they are shown alone, from the size. View ›
Pixel Probe and Settings › Viewing › Pixel probe are one setting, on by
default, applied at once.

**The presets, in order.**

1. The file's: each Window Center and Width pair, named by its Window Center
   & Width Explanation or "Window 1", "Window 2"…; then each VOI LUT
   Sequence item, named by its LUT Explanation or "VOI LUT 1"…; read from
   where SRS-071 reads the VOI (the top level, else the functional groups),
   in display units (a MONOCHROME1 window reflected and a LUT mirrored as
   SRS-071 does for the window it opens with). A pair whose width is not
   positive is left out.
2. The modality group, built in: for CT, Soft tissue 40/400, Lung
   −600/1500, Bone 400/1800, Brain 40/80, Mediastinum 50/350 (centre/width).
3. The user's, each for one modality or for all; only those that fit the
   image's modality are offered.
4. Full pixel range: the first frame's lowest to highest value, with no
   VOI LUT.

A VOI LUT preset brings its LUT, and every other preset takes it off.

**Where.** A combo at the left of the Center/Width sliders shows the preset
in force by name and values, and "Custom" once the window is moved by hand
(a slider or a window drag); its last entry is Save current as preset….
Right-click or hold the Window/Level tool, or open View › Window Preset, for
the same list as a menu, the preset in force ticked and each entry's key at
its right. Keys 1 to 9 apply the first nine entries before the full range
to the active slot, and 0 the full range; a key typed into a text field is
the field's.

**Saving and managing.** Save current as preset… asks for a name, and
"This modality" or "All modalities" (only All when the file has no
Modality); one of the same name and modality is replaced; the slot then
shows it in force. A window over a VOI LUT cannot be saved: its values mean
nothing without the LUT. Settings › Viewing › Window presets… opens a table
of the user's presets (Name, Modality, Centre, Width) with Add, Remove,
Move Up, Move Down and drag to reorder, and "Show built-in CT presets";
OK keeps the table, Cancel nothing. The built-in presets are not rows, so
they cannot be changed, only hidden.

**Per slot.** Each slot has its own preset in force. Opening another file in
a slot keeps a user or modality preset in force if it is offered for the new
image; otherwise the image opens as SRS-027 and SRS-075 say, with the file's
own first window, or its full range. Reset goes back to the preset the image
opened with.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-077-1 | With the probe on, the pointer over a pixel in any slot shows the slot (two slots or more), position, frame (multi-frame), stored, rescaled (when rescaled) and shown values, or the colour components, in the status bar left of the problem counts, whole even at the window's smallest width beside a long path; off the pixels the item is blank and keeps its width. View › Pixel Probe and Settings › Viewing turn it off. |
| AC-077-2 | The probe's position is the stored frame's under any rotation, flip, zoom and pan, and its values equal the pipeline's for that pixel for MONOCHROME1 and 2, rescaled CT, a fractional rescale, a Modality LUT, a VOI LUT, RGB, YBR and palette images, the view's inversion included. |
| AC-077-3 | The preset list holds the file's named windows and VOI LUTs first, then the modality group (CT), then the user's presets for the modality or all, then Full pixel range. |
| AC-077-4 | Choosing a preset from the combo, the Window/Level tool's menu, View › Window Preset or keys 1 to 9 and 0 applies it to the active slot and shows its name in the combo and the readout; the keys do nothing while a text field has focus. |
| AC-077-5 | Moving the window by hand shows "Custom"; Save current as preset… keeps it, in force and listed under the user's, for this modality or all. |
| AC-077-6 | The user's presets can be added, changed, removed and reordered in Settings; the built-in ones can be hidden but not changed. |
| AC-077-7 | A user or modality preset stays in force on the next file in its slot when it fits that file's modality; otherwise the file's own first window is used. |

## Traceability

- Verified by `tests/test_pixel_probe.py`, `TC-PROBE-01` … `TC-PROBE-11`
  (with 01b and 02b), and `tests/test_window_presets.py`, `TC-WPRE-01` …
  `TC-WPRE-12` (with 01b, 01c and 08b), each citing the criterion it covers.
  As with the other post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- Reading a pixel: `render.probe.ProbeInfo`, kept by
  `ui.image_panel.prepare_image` with the frames, and `read_pixel`, which
  works Shown out with `render.pixmap.window_pixels`, the arithmetic of
  `window_to_uint8`'s table value by value. The pointer to the pixel:
  `DicomImagePanel.pixel_at`, through the drawn part's source rectangle and
  the inverse of the turn `QPixmap.transformed` applies.
- The presets: `core.window_presets` (`WindowPreset`, `preset_list`, the
  JSON), `render.voi.file_windows`, and on the panel `window_presets`,
  `preset_keys`, `apply_preset`, `apply_preset_key`, `set_window_presets`.
- The window: `app.viewing.ViewingMixin` (the status item, the menus, the
  keys, `save_window_preset`, `manage_window_presets`), the dialogs in
  `ui.window_presets_dialog`, and `ToolRail.window_menu`.
- The settings: `PIXEL_PROBE`, `WINDOW_PRESETS`, `BUILT_IN_PRESETS` in
  `app.settings_store`.

## Notes

Amends SRS-048 (the status bar's path is cut in the middle when the bar is
short of room, whole in its tooltip), SRS-026 (a preset combo stands at the left of the sliders, which
mark the window Custom when moved), SRS-027 (a kept user or modality preset
comes before the file's window on opening another file in a slot), SRS-059
(the Window/Level tool has a presets menu on right-click or hold), SRS-071
(the file's other windows and VOI LUTs, not only the first, are offered) and
SRS-075 (Viewing gains Pixel probe and Window presets…).

**Readings of the design.**

- The viewer has no window readout in the image's corner; the combo shows
  the name and values, and its tooltip and accessible description carry the
  readout, `W 1500  L -600 · Lung`.
- Keys 1 to 9 number the entries before the full range, so 0 is always the
  full range and never also a numbered entry; a tenth preset and beyond have
  no key.
- The colour components and Shown both include the view's inversion: they
  are what is drawn.
- The design does not say what the keys do with the PACS page in front; they
  do nothing there.
- Move Up and Move Down are beside drag to reorder, so that the table can be
  reordered from the keyboard.
