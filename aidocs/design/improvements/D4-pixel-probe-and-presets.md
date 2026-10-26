# D4 — Pixel probe and window presets

Feature 17b, on top of R4 (17a: VOI LUT in the pipeline, actual-size zoom).
Canvas board: **D4 · Pixel probe and window presets (17b)**.

## Pixel probe

**Where.** A status bar item, right of centre and left of the problem counts
(D1) and "Not for diagnostic use". Mono digits (`tag-value` family) so the
numbers do not jitter; labels in `fg-muted` on the dark theme, `status-fg` at
reduced emphasis on the light theme's status bar. Nothing is drawn on the image.

**When.** While the pointer is over pixel data in any slot, whether that slot
is active or not, with any tool. Over the black margin, another widget, or with
no image, the item is blank but keeps its width. It does not need a click and
does not take focus. On by default; View › Pixel Probe and Settings › Viewing
turn it off.

**What it says**, in this order:

| Part | Shown | Example |
|---|---|---|
| Slot | The slot letter, when there are two or more slots | `A` |
| Position | Column and row of the stored pixel, from 0 | `x 212 y 140` |
| Frame | For multi-frame images | `Frame 12/48` |
| Stored | The stored value (after sign extension) | `Stored 424` |
| Rescaled | Only when slope ≠ 1 or intercept ≠ 0. Labelled `HU` for CT, else the Rescale Type, else `Rescaled` | `HU −600` |
| Shown | The displayed grey level 0–255 after VOI and presentation, inversion included | `Shown 128` |
| Colour | Instead of Stored/Rescaled/Shown for RGB and YBR (after conversion): `R G B`; for palette colour: `Stored` then `R G B` | `R 182 G 96 B 64` |

The values must come from the same pipeline the image is drawn with (R4), so
the probe doubles as the check that windowing is right.

## Window presets

**Sources, in list order:**

1. **From the file.** Each Window Center/Width pair, named by Window Center &
   Width Explanation (0028,1055), or "Window 1", "Window 2"… when unnamed. Then
   each VOI LUT Sequence item, named by LUT Explanation (0028,3003).
2. **Modality group.** Built in, shown only for that modality. CT for now:
   Soft tissue 40/400, Lung −600/1500, Bone 400/1800, Brain 40/80, Mediastinum
   50/350. Values are centre/width.
3. **Yours.** Saved by the user, each tied to a modality or to all.
4. **Full pixel range**, then **Save current as preset…**.

**Where it is offered:**

- A **Preset** combo at the left of the Center/Width controls under the image.
  It shows the current preset's name and values, or "Custom" once the window
  has been dragged or the sliders moved.
- The same list as a menu on **right-click or long-press of the Window/level
  tool** in the tool rail. The current one is ticked.
- **Keys 1 to 9** apply the first nine entries of the list in the order above
  (file first) to the active slot, and **0** applies full range. The key is
  shown at the right of each menu entry. Keys do nothing while a text field has
  focus.
- The window readout in the image corner (and the slot's Center/Width labels)
  add the name: `W 1500  L -600 · Lung`.

**Saving and editing.** *Save current as preset…* asks for a name (and offers
"This modality" or "All modalities"). Settings › Viewing › *Window presets…*
opens a small table of the user's presets: Name, Modality, Centre, Width; Add,
Remove, drag to reorder; and a checkbox "Show built-in CT presets". Built-in
values are not editable.

Presets apply per slot; changing file in a slot keeps a user or modality
preset if it fits the new file's modality, otherwise it goes back to the file's
own first window (SRS-027).

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | With the probe on, moving the pointer over pixels in any slot shows the slot, position, frame (multi-frame), stored, rescaled (when rescaled) and shown values, or the colour components, in the status bar; off the pixels the item is blank and keeps its width. |
| AC-2 | Probe values equal the pipeline's values for that pixel, for MONOCHROME1 and 2, rescaled CT, VOI LUT, RGB, YBR and palette images. |
| AC-3 | The preset list contains the file's named windows and VOI LUTs first, then the modality group, then user presets, then Full pixel range. |
| AC-4 | Choosing a preset, by combo, tool-rail menu or keys 1–9 and 0, applies it to the active slot and shows its name in the combo and the corner readout. |
| AC-5 | Moving the window by hand shows "Custom"; Save current as preset… stores it and it appears under Yours. |
| AC-6 | User presets can be added, removed and reordered in Settings; built-in ones can be hidden but not changed. |

## Not in this design

Region-of-interest statistics, a probe pinned to a point, and presets for
modalities other than CT. The tool rail's measure tools stay as they are.
