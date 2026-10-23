# SRS-067 — Save a slot layout as a preset and apply it to a study

| Field | Value |
|---|---|
| **ID** | SRS-067 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/presets.py`, `dicomviewer/app/presets.py`, `dicomviewer/app/window.py`, `dicomviewer/ui/pacs.py`, `dicomviewer/ui/icons.py` |
| **Status** | Implemented |

## Requirement

The system shall save the slot layout on screen, and the scan type each
slot shows, as a named preset; and shall apply a saved preset to a study,
putting in each slot that study's series of the slot's scan type.

## Rationale

Step 23 of the UI redesign plan ("Layout presets"): "As a user who reads
the same kind of exam every day, I want to save a slot layout and reuse
it, so that my screen is set up in one click." The story's third point,
picking the preset automatically from the scan type, is marked "later
still" and is not part of this step.

**Saving.** *View → Layout → Save Layout as Preset…*, or the title bar's
preset button beside the layout switcher, asks for a name, suggesting the
slots' scan types ("T2 · Diffusion · —"). The preset keeps the layout (1,
2, 3 or 4 slots) and each shown slot's scan type, read from its file's
Modality and Series Description by the same rule the PACS page groups
series by (SRS-065); a slot with no file is kept as empty. A preset of the
same name is replaced. With no file in any slot nothing is saved, and the
viewer says why. Presets are kept in the settings as JSON
(`layout_presets`); an entry that cannot be read is left out.

**Applying.** *View → Layout → Apply Preset*, the title bar's preset menu,
or *Open with a layout preset* in the PACS study details lists the
presets, each with its slots' types. Each slot gets the study's first
series of its scan type, by series number, that a slot before it did not
take, showing that series' first image. The layout is set to the preset's
(for this session, not remembered) and slot A ends active.

- On the viewer, the study is the open file's, read from its folder:
  headers only, files of other studies passed over.
- On the PACS page, the study is the selected one, matched against its
  listed series. Only the series placed are retrieved (SRS-065), into the
  study's folder.

A slot whose scan type the study lacks, or that the preset leaves empty,
is closed (asking first about unsaved edits), so nothing of another study
is left beside this one. The status bar names each slot left empty and
why ("No Perfusion series for slot C in this study: left empty."). If the
study has none of the preset's types, nothing is opened and the status bar
says so. If a slot's unsaved edits are kept when asked, it and the slots
after it are left as they were, and the status bar says the preset was
applied only in part (TC-PLAIN-06).

**Deleting.** *View → Layout → Delete Preset*, or the title bar's menu,
deletes a preset by name.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-067-1 | The layout and each slot's scan type are saved under a name; the same name replaces; with no file open nothing is saved. |
| AC-067-2 | Applied on the viewer, each slot shows the open study's first series of its scan type; a slot whose type is missing is emptied and named. |
| AC-067-3 | Applied on the PACS page, the selected study's matching series alone are retrieved and shown; a study with none of the types opens nothing. |
| AC-067-4 | The presets are listed to apply and delete in View → Layout and the title bar, and to apply in the PACS study details. |

## Traceability

- Verified by `tests/test_layout_presets.py`, `TC-PRESET-01`,
  `TC-PRESET-01b`, `TC-PRESET-02`, `TC-PRESET-03`, `TC-PRESET-04`,
  `TC-PRESET-04b`, `TC-PRESET-05`.
- Implemented by `LayoutPreset`, `match`, `study_series`, `dataset_kind`
  and the JSON helpers in `core/presets.py`; `PresetsMixin` in
  `app/presets.py`; the menu entries and title bar button in
  `app/window.py`; `PacsPage.preset_button` in `ui/pacs.py`; and the
  `layout-preset` icon in `ui/icons.py`.

Amended by SRS-079 (R12, design D6): applied on the viewer to a study the
explorer's Studies view has grouped, a preset takes the study's series from
that grouping, subfolders included.
