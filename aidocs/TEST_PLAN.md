# DICOM Viewer — Test Automation Plan

**Scope:** whole repository at commit `e10dfd5` (branch `main`)
**Application under test:** `main.py` — 1,871 lines, single module, PyQt6 · pydicom · numpy · PyMuPDF
**Current automated coverage:** none. No `tests/` directory, no test runner configured, no CI.
**Inputs to this plan:** [requirements/](requirements/) (38 requirements, 295 acceptance criteria, reverse-engineered from the code) and [code-review.md](code-review.md) (27 findings, 3 critical / 12 major / 12 minor).

This document is the plan only. **No test code is written here.** It defines what needs coverage, at what test level, with what infrastructure, and in what order.

> **Note on file references.** This document was written against commit
> `e10dfd5`, when the whole application was a single 1,871-line `main.py`, and
> its `main.py:<line>` citations are preserved as the record of that analysis.
> The code now lives in the `dicomviewer` package; see the project structure in
> [../README.md](../README.md) for where each area moved, or
> [requirements/](requirements/), whose sources name the current modules.

---

## 1. How this plan is organized

- **Section 3** breaks the codebase into modules/features and lists every one that needs coverage, each tagged with its test level(s) and cross-referenced to the requirement(s) and code-review finding(s) it corresponds to.
- **Section 4** is the priority-ordered execution plan — the phases to actually work through.
- **Section 2** and **Sections 5–8** cover the infrastructure decisions the plan depends on: what "unit/integration/e2e" mean for this app, what test data it needs, how to drive Qt headlessly, and what is explicitly out of scope.

Every checkbox item's traceability tag — `SRS-0xx`, `AC-0xx-n`, or a code-review ID like `D2`/`M1`/`S3` — points at the existing documents rather than restating them. A requirement's own file lists the acceptance criteria a test for it should assert.

---

## 2. Test levels, defined for this application

| Level | What it exercises | Runs against | Typical tool |
|---|---|---|---|
| **Unit** | One function or one class method, in isolation. No file I/O beyond in-memory objects, no real dialogs. | A `pydicom.Dataset` built in-memory, a `numpy` array, a string. | `pytest` |
| **Widget** *(a unit test with Qt in the loop)* | One `QWidget` subclass's behaviour — painting geometry, signal emission, state after a method call — without the rest of the application. | A single widget instantiated under a headless `QApplication`. | `pytest` + `pytest-qt` |
| **Integration** | Several components wired together as they are inside `DicomViewerApp`, exercising a real signal/slot chain, but still in-process and without spawning the OS's native dialogs. | The main window, with `QFileDialog`/`QMessageBox`/`QInputDialog` monkeypatched to return fixed values. | `pytest` + `pytest-qt` + monkeypatch |
| **End-to-end (E2E)** | A full user workflow from the outside in — launch, open a file, interact, save — assembled from the same building blocks as integration tests but scripted as a scenario a user would actually perform, and checked against the file that lands on disk. | The full `DicomViewerApp` (or the packaged executable, for the smoke subset), a real temp file on disk. | `pytest` + `pytest-qt` + `pydicom` (to re-read what was written) |

Rule of thumb used throughout Section 3: if a requirement's acceptance criteria can be checked by calling a static method or a module-level function with plain arguments, it is unit-level. If they require a live `QWidget` to observe painting, hit-testing, or a signal, they are widget-level. If they require two or more of the application's components to talk to each other (tag tree → dialog → dataset → status bar), they are integration-level. If they describe a sequence of user actions ending in a file on disk or a persisted setting, they are E2E.

---

## 3. Coverage checklist by module / feature

### 3.1 Pure logic — module-level helpers (Unit)

No `QApplication` needed. These are the highest value-per-effort tests in the codebase: fast, deterministic, and they underpin every editing and rendering path above them.

- [ ] `format_value()` — value formatting for the tag tree, including the Pixel Data / binary / SQ / truncation / unreadable-value branches — **SRS-011**, all AC-011-*
- [ ] `tag_str()` — `(GGGG,EEEE)` formatting — **SRS-010**, AC-010-2
- [ ] `value_to_edit_str()` — multi-value → backslash-joined string, `None` → empty string — **SRS-017**, AC-017-3
- [ ] `_lenient_float()` — comma-as-decimal-separator tolerance — **SRS-019**, AC-019-5
- [ ] `_is_na()` / `_has_na()` — the `n/a` marker detector, scalar and multi-value — **SRS-020**, AC-020-1
- [ ] `_parse_sector_value()` — numeric vs. `n/a` sector value parsing — **SRS-020**, AC-020-6/7; **SRS-030/031**
- [ ] `_set_element_value()` — validated assignment vs. the private-`_value` bypass for `n/a` in a numeric VR — **SRS-020**, AC-020-2/4/5; regression-tag against **code-review Q2** (undocumented dependency on a pydicom private attribute)
- [ ] `parse_edit_str()` — every VR branch (DS/FL/FD, IS/SL/SS/UL/US/SV/UV, string), separator handling, empty input, multi-value type inference — **SRS-019**, all AC-019-*; must include the known-deviation cases as explicit regression tests (integer VR does not accept `n/a`; empty-part handling differs by VR family)
- [ ] `DicomTagTree._natural_key()` *(module-adjacent, but pure)* — number-aware sort ordering (`file2` before `file10`) — **SRS-008**, AC-008-6
- [ ] `DicomViewerApp._is_browsable()` — extension/dotfile filter logic (can be unit-tested by calling the bound method with a stub `self`, or refactored to a free function first — see Section 7) — **SRS-008**, AC-008-1/2/3

### 3.2 Pure logic — sector detection (Unit, no widget needed)

`_try_auto_rnfl` and `_try_auto_macula` are `@staticmethod`s that take a `pydicom.Dataset` and return plain data. They are the highest-risk *undertested* logic in the app — private-tag parsing with silent-skip-on-failure — and need a dedicated, deliberately adversarial test set, not just happy-path.

- [ ] `SectorPanel._try_auto_rnfl()` — happy path: well-formed `(3F93,101F)` sequence with a `TSNIT`/`RNFL` item, all 12 keys, JSON as `str` — **SRS-030**, AC-030-1/2/3/4
- [ ] `_try_auto_rnfl()` — JSON payload as `bytes` instead of `str` — AC-030-2
- [ ] `_try_auto_rnfl()` — `n/a` marker present in one or more of the 12 sector values and/or the total — AC-030-7/8
- [ ] `_try_auto_rnfl()` — item present but missing one of the 12 required keys → skipped, search continues — AC-030-9
- [ ] `_try_auto_rnfl()` — malformed JSON in the payload → skipped, search continues — AC-030-9
- [ ] `_try_auto_rnfl()` — no `(3F93,101F)` sequence at all, and an empty sequence — AC-030-10
- [ ] `SectorPanel._try_auto_macula()` — happy path, including the "probe item 2 first" ordering — **SRS-031**, AC-031-1
- [ ] `_try_auto_macula()` — same adversarial set as RNFL: `bytes` payload, `n/a` values, missing keys, malformed JSON, absent sequence — AC-031-2/9/10
- [ ] `_try_auto_macula()` — `Total` present vs. absent vs. `n/a` — AC-031-7/8

### 3.3 Rendering math (Unit, `QApplication` required for `QPixmap`/`QImage` construction but no widget shown)

- [ ] `array_to_qpixmap()` — grayscale windowing arithmetic: value at `wc - ww/2` maps to 0, at `wc + ww/2` maps to 255, clamping outside that range — **SRS-026**, AC-026-3
- [ ] `array_to_qpixmap()` — zero-width guard (divisor floored at 1) — AC-026-4; regression test for **code-review M5**'s note that a dataset-supplied width of 0 is *not* floored before reaching this function
- [ ] `array_to_qpixmap()` — colour path: 3-channel RGB array → `Format_RGB888`; single-channel array on the colour branch → falls through to `Format_Grayscale8` — regression test locking in **code-review M2** (PALETTE COLOR renders as grayscale) as a known-bad baseline until fixed
- [ ] `array_to_qpixmap()` — output pixmap dimensions match input array dimensions for both branches

### 3.4 `TagEditDialog` (Widget)

- [ ] Non-binary, non-SQ VR: dialog shows tag/VR/description, pre-fills current value, accepts edited text — **SRS-017**, AC-017-1/2/3
- [ ] Binary VR / Pixel Data: dialog shows the byte-count message, no edit field, OK disabled — **SRS-018**, AC-018-3/4
- [ ] SQ VR: dialog shows the DICOM-JSON text area pre-filled from the sequence; a sequence that fails to serialize shows the error comment instead of crashing — **SRS-021**, AC-021-1/2/3
- [ ] SQ VR accept: valid JSON array → sequence reconstructed; non-array top-level JSON → "Invalid JSON" warning, dialog stays open — AC-021-4/5/6
- [ ] Non-SQ accept: unparseable text for the element's VR → "Invalid Value" warning naming the VR, dialog stays open, no assignment made — **SRS-019**, AC-019-9/10
- [ ] Cancel at any VR branch → `get_result_value()` is `None`, no exception

### 3.5 `DicomTagTree` (Widget)

- [ ] `populate()` — one dataset with a flat mix of VRs produces exactly one row per element, correct 4-column content — **SRS-010**, AC-010-1..7
- [ ] `populate()` — nested SQ produces `Item i` rows with the right count and correct recursive population, to at least 3 levels of nesting — **SRS-012**, AC-012-1..6
- [ ] `populate()` — element that raises on retrieval (simulate via a dataset with a value pydicom itself will choke on, e.g. a DS with a comma decimal) → red `<unreadable: ...>` row, rest of dataset still renders — **SRS-013**, AC-013-1/2/5
- [ ] `populate()` on `None`/empty dataset vs. re-populate clearing prior rows — AC-010-10
- [ ] Double-click routing: non-binary/non-SQ element row emits `edit_requested`; binary/Pixel-Data row does not; `Item i` row (no stored element) does not — **SRS-017/018**, AC-017-8, AC-018-1/2
- [ ] `filter()` — substring match across all 4 columns, case-insensitive, whitespace-trimmed — **SRS-014**, AC-014-2..5/9
- [ ] `filter()` — ancestor/descendant visibility propagation (a non-matching parent of a matching child stays visible; all descendants of a match stay visible) — AC-014-6/7
- [ ] `filter()` — auto-expansion of matching rows, and that clearing the filter restores all rows without restoring prior collapse state — AC-014-8/10, AC-014-12
- [ ] `expandAll()` / `collapseAll()` wiring — **SRS-015**, AC-015-3/4

### 3.6 `DicomImagePanel` (Widget)

- [ ] `load_dataset()` — grayscale MONOCHROME2 dataset renders; label cleared; nav/W-L widgets shown appropriately — **SRS-023/024**, AC-023-1/2, AC-024-2
- [ ] `load_dataset()` — MONOCHROME1 inversion direction: minimum stored value renders bright — **SRS-024**, AC-024-4 (assert the corrected direction, not the code's own inverted comment)
- [ ] `load_dataset()` — colour (RGB) dataset renders on the colour branch, W/L controls hidden — AC-023-3, AC-024-3
- [ ] `load_dataset()` — pixel data that raises on decode → `Cannot render image:` message, tag tree still populates (integration-adjacent; verify at this level that the panel itself doesn't raise) — AC-023-4/7
- [ ] `load_dataset()` — MONOCHROME1 + explicit `WindowCenter`/`WindowWidth` on the dataset → regression test locking in **code-review M5** (window applied to already-inverted data) as the known-bad baseline until fixed
- [ ] `load_dataset()` — `WindowCenter`/`WindowWidth` absent → auto-window from frame min/max — **SRS-027**, AC-027-3/5/6
- [ ] `load_dataset()` — `WindowCenter` supplied as a plain string (not a `MultiValue`) → regression test for the `hasattr(..., "__iter__")` robustness gap noted in SRS-027
- [ ] Multi-frame split: 3-D grayscale array with `NumberOfFrames > 1` → N frames; 4-D array → N frames unconditionally (not gated on colour) — **SRS-025**, AC-025-2/3
- [ ] Multi-frame split: declared frame count that doesn't match array shape → falls back to a single frame; and the known-unhandled case (1 declared frame, 3-D grayscale array) raises during render — regression test for the SRS-025 known deviation
- [ ] Frame navigation: prev/next enable state at the first/last frame, indicator text, clamping — AC-025-6..10
- [ ] Window/level sliders: moving Center or Width re-renders and updates the read-out — **SRS-026**, AC-026-5; assert `_rebuild_pixmaps()` is called once per change (regression guard for **code-review P1** once fixed to be per-frame)
- [ ] Window/level slider range derivation from the initial centre/width — AC-026-7/8
- [ ] Encapsulated PDF detection: SOP Class UID match, MIME-type substring match, magic-bytes fallback, and that detection takes priority over pixel data — **SRS-029**, AC-029-1..4
- [ ] PDF load: multi-page document renders one frame per page, in order, navigable via the same frame controls — AC-029-5/6
- [ ] PDF load: unextractable document data / non-PDF data / zero-page document → the three distinct in-place messages — AC-029-7/8/9
- [ ] PDF load: a rendering failure mid-loop → regression test for **code-review S1** (unguarded loop, leaked document) as the known-bad baseline
- [ ] Viewport fit: displayed pixmap preserves aspect ratio and fits the scroll area on both initial display and on simulated resize — **SRS-028**, AC-028-1..4

### 3.7 Sector wheels — `RNFL12Widget`, `Macula6Widget` (Widget)

- [ ] `set_values()` / `clear()` — value array padded/truncated to `N`, colour-by-populated-vs-empty — **SRS-030/031**
- [ ] `RNFL12Widget` hit-testing: `mousePressEvent` at a point inside each of the 12 sectors emits `sector_clicked` with the correct index; a click outside the wheel radius is ignored; a non-left-button click is ignored — **SRS-030**, AC-030-5, **SRS-032**, AC-032-1/3 (verify all 12 sectors individually, and the two wrap-around boundary sectors specifically, since round-trip verification already confirmed the angle arithmetic — this test locks that arithmetic in as a regression, it does not need to re-derive it)
- [ ] `Macula6Widget` hit-testing: the analogous test for all 6 sectors, plus the "inside the fovea circle" exclusion case — **SRS-031**, AC-031-3/6, **SRS-032**, AC-032-2
- [ ] Painting at degenerate sizes: radius below the 10px skip-all-drawing threshold and below the 30px label-suppression threshold do not raise — geometry robustness, no direct AC but protects AC-030-7/AC-031-5

### 3.8 `SectorPanel` (Widget/Integration)

- [ ] `load_dataset()` — both wheels populate independently; either-populated is sufficient to report "found" — **SRS-030/031**, **SRS-033** AC-033-4
- [ ] `load_dataset()` — neither wheel finds data → both cleared, `found == False` — AC-030-10, AC-031-10
- [ ] `_edit_sector()` — numeric entry updates the widget display and writes back into the correct JSON key of the correct sequence item, re-serializes, emits `data_modified` — **SRS-032**, AC-032-6/9/10
- [ ] `_edit_sector()` — `n/a` entry accepted and written as the marker — AC-032-7
- [ ] `_edit_sector()` — invalid entry (neither numeric nor `n/a`) → warning, no write — AC-032-8
- [ ] `_edit_sector()` — cancel / empty text → no change — AC-032-5
- [ ] `_edit_sector()` — wheel with no originating tag (`item_idx is None`) → regression test for the **SRS-032 / code-review D3** known deviation: currently updates the display with no write-back and no message
- [ ] `_edit_sector()` — write-back raises → regression test for the other half of **D3**: "Save Failed" warning shown, but the widget already shows the new value (display/dataset desync)

### 3.9 `DicomViewerApp` — file opening (Integration)

- [ ] Open via dialog: `QFileDialog.getOpenFileName` monkeypatched to return a path → `load_file` invoked with it; cancel (empty return) → no load — **SRS-001**, AC-001-1..5
- [ ] Drag-and-drop: synthesize a `QDropEvent` with a local-file URL list → first file loaded, extras ignored; non-local/empty URL list not accepted — **SRS-002**, AC-002-1..4
- [ ] `load_file()` — non-existent path → "File Not Found" warning with the resolved path, state unchanged — **SRS-007**, AC-007-1/3/4/5
- [ ] `load_file()` — path exists but `dcmread` raises → "Error Reading File" critical dialog, state unchanged — AC-007-2/3/4/5
- [ ] `load_file()` — file with no preamble / no file-meta group still loads (lenient read) — **SRS-006**, AC-006-1..4
- [ ] `load_file()` on success — window title, status bar text (size + top-level tag count, excluding file-meta group), tag tree, image panel, sector panel, and tab selection all updated consistently — **SRS-010/016/023/033**
- [ ] Recent files: successful load/save prepends the path, de-duplicates by moving to front, caps at 10, prunes files deleted since the list was last written to — **SRS-005**, AC-005-1..10
- [ ] Recent files menu: empty-state placeholder, activating an entry loads it, "Clear Recent Files" empties the list and persists — AC-005-6..9
- [ ] Command-line argument: `main()`'s handling of `sys.argv[1]` — window shown before load is attempted; this is best covered as a subprocess-launch E2E test (see 3.13), not an in-process integration test — **SRS-003**
- [ ] macOS `FileOpen` event → `load_file` invoked; event arriving before a window exists is a no-op — **SRS-004**, AC-004-3 (platform-conditional; see Section 6)

### 3.10 `DicomViewerApp` — folder browsing (Integration)

- [ ] `_scan_folder()` — builds the sibling list from a temp directory containing a mix of `.dcm`, `.dicom`, extensionless, dotfiles, and an unrelated extension; correct inclusion/exclusion and natural sort order — **SRS-008**, AC-008-1..6
- [ ] `_scan_folder()` — the open file is included even if its own extension would otherwise exclude it — AC-008-5
- [ ] `_scan_folder()` — unlistable folder (simulate via a path removed after `load_file` resolves it, or monkeypatch `os.listdir` to raise) → degrades to a single-file list, nav disabled — AC-008-11
- [ ] `_navigate()` — prev/next enable state and position indicator at the start/end of the list — AC-008-7/8
- [ ] `_navigate()` — folder list becomes stale after Save As to a different directory — regression test for the SRS-008 known deviation
- [ ] `_confirm_discard_if_modified()` in isolation — Save/Discard/Cancel branches with `QMessageBox.question` monkeypatched to each return value — **SRS-009**, AC-009-1..6
- [ ] End-to-end unsaved-edit guard across *all six* switch/shutdown paths (dialog open, recent-file open, drag-drop, OS open event, folder navigate, window close) — this is where the **SRS-009 / code-review D1** known deviation lives: today only the folder-navigate path calls the guard. Write this as one parametrized test over all six paths so the fix's completeness is machine-checked, not just the one path that currently works.

### 3.11 `DicomViewerApp` — tag editing integration (Integration)

- [ ] Double-click → `TagEditDialog` → OK → tree row's Value column refreshed, `_modified` set, title bar bullet appears — **SRS-017**, AC-017-6/7, **SRS-022**, AC-022-2
- [ ] SQ edit → tree children rebuilt from the new sequence, row left expanded — **SRS-021**, AC-021-7/8
- [ ] Edit while a tag filter is active → regression test for the SRS-014/SRS-017 known gap (filter not re-applied after edit)
- [ ] Title bar exact string content on load / on edit / on save / on failed save — **SRS-022**, AC-022-1..7 (assert the literal em dash and bullet character, not an ASCII approximation)

### 3.12 `DicomViewerApp` — saving (Integration)

- [ ] `save_file()` with no current path → falls through to Save As — **SRS-034**, AC-034-9
- [ ] `save_file()` to an existing path — written file re-read with `pydicom.dcmread` and asserted to contain the edits made through both the tag dialog and the sector wheels — AC-034-3
- [ ] `save_file()` success — modification indicator cleared, status bar refreshed from the new file, recent-files updated — AC-034-4/5/6
- [ ] `save_file()` failure (simulate via read-only target path or monkeypatched `Dataset.save_as` raising) — "Save Failed" critical dialog, modification indicator *stays set* — AC-034-7/8
- [ ] `save_file()` interrupted mid-write — regression test for **code-review D2** (non-atomic write: original file corrupted on failure) — requires a fault-injection fixture that raises partway through `save_as`; see Section 5
- [ ] `save_file_as()` — dialog pre-filled with current path; cancel leaves state untouched; success retargets `current_file`, title, status bar, recent files — **SRS-035**, AC-035-1..10
- [ ] Round-trip fidelity — write, then read back with a fresh `dcmread`, and assert element-for-element equality for every VR family touched by the edit tests above, with particular attention to the `n/a`-marker elements (**SRS-020**) and the sector JSON payload's byte-vs-str type (regression test for **code-review S3**)
- [ ] SOP Instance UID is unchanged after a save that modifies content — regression test for **code-review M4**

### 3.13 `DicomViewerApp` — application shell (Integration / E2E)

- [ ] Window geometry & splitter persistence — `QSettings` round-trip: save on close, restore on next construction, defaults when absent — **SRS-036**, AC-036-1..8
- [ ] Quit vs. Close Window — regression test for the SRS-036/037 known deviation that `QApplication.quit()` bypasses `closeEvent`
- [ ] Keyboard shortcuts — every `QAction`'s bound `QKeySequence` matches what SRS-038 specifies, checked via the action objects rather than by simulating physical key presses where platform key-mapping would make the test non-portable — **SRS-038**, AC-038-1..7
- [ ] Expand All / Collapse All menu wiring — **SRS-015**
- [ ] Tab auto-selection: Sector Analysis raised when either wheel found data, Image raised otherwise, on every load — **SRS-033**, AC-033-2/3
- [ ] `DicomApplication` macOS lifecycle — `setQuitOnLastWindowClosed(False)` effect, reactivation show/raise — **SRS-037** (platform-conditional; see Section 6)

### 3.14 End-to-end scenarios (E2E)

These assemble the integration-level pieces above into the sequences a user actually performs, and are what should run in CI as the release gate.

- [ ] **E2E-1 — Open, inspect, close.** Launch the app in-process, load a synthetic multi-VR dataset, assert the tag tree and status bar reflect it, filter for a known tag, close with no edits made (no prompt expected).
- [ ] **E2E-2 — Edit and save round-trip.** Load a file, edit a DS tag and an SQ tag through the real dialog flow, save, reload the saved file into a fresh dataset object, assert both edits persisted correctly.
- [ ] **E2E-3 — Sector detection, edit, save round-trip.** Load a synthetic Topcon-shaped private-tag dataset, assert both wheels populate, click a sector, enter a new value, save, reload, assert the JSON payload reflects the edit.
- [ ] **E2E-4 — Multi-frame navigation with window/level.** Load a synthetic multi-frame grayscale dataset, step through all frames, adjust Center and Width, assert the displayed pixmap changes and frame indicator tracks correctly throughout.
- [ ] **E2E-5 — Encapsulated PDF.** Load a synthetic encapsulated-PDF dataset (small generated PDF bytes), assert it takes priority over any pixel data present and all pages are navigable.
- [ ] **E2E-6 — Folder browsing with unsaved-edit interruption.** Open file 1 of 3 in a folder, edit a tag, attempt to navigate to file 2, verify the Save/Discard/Cancel prompt appears and each choice behaves correctly.
- [ ] **E2E-7 — Recent files across a simulated restart.** Open two files, close the app object, construct a fresh one against the same `QSettings` scope, assert the recent list survived.
- [ ] **E2E-8 — Malformed/hostile file survival.** Feed the app a battery of malformed files (truncated, non-DICOM bytes with a forced read, a DS element with a comma decimal, a PDF-detected dataset with corrupt PDF bytes) and assert the app reports an in-place error and remains responsive for the next file, for every case in the battery.
- [ ] **E2E-9 (smoke, packaged build) — Cold launch.** Launch the actual built executable (`dist/DICOM Viewer.exe` / `.app`) with a file path argument, assert it opens and shows the file's title within a timeout. Run on both target platforms after every packaging change; this is the one test tier allowed to touch the real build output. See Section 8 for what this tier explicitly does not attempt.

---

## 4. Priority order

Phases are meant to be worked sequentially; later phases assume earlier ones exist and pass. Within a phase, items are listed in the order they unblock the most subsequent work.

### Phase 0 — Infrastructure (prerequisite to everything else)
- [ ] Stand up `pytest` + `pytest-qt`, headless Qt (`QT_QPA_PLATFORM=offscreen`), and the directory layout in Section 5
- [ ] Build the synthetic-DICOM fixture factory (Section 5) — almost every later test depends on it
- [ ] Wire `QFileDialog` / `QMessageBox` / `QInputDialog` monkeypatch helpers as shared fixtures
- [ ] Add `pytest-cov` and agree a coverage target (suggest: 90% for Section 3.1–3.3 pure logic, 70% overall as a floor, not a ceiling, once the suite matures)

### Phase 1 — Pure logic unit tests (3.1–3.3)
Highest value per hour: no Qt, no I/O, fast, and everything downstream depends on this logic being correct. Do this before touching any widget.
- [ ] `format_value`, `parse_edit_str`, `_lenient_float`, `_is_na`/`_has_na`, `_set_element_value` (3.1)
- [ ] `_try_auto_rnfl`, `_try_auto_macula` — full adversarial set, not just happy path (3.2)
- [ ] `array_to_qpixmap` windowing arithmetic (3.3)

### Phase 2 — Regression tests for the 3 critical + highest-impact major findings
Write these **as part of fixing** the corresponding code-review finding, not before — a regression test for a bug that hasn't been triaged yet just documents the bug. Sequence matches the code review's own "what I would do first" list.
- [ ] D2 — atomic save (3.12)
- [ ] D1 — unsaved-edit guard on all six paths (3.10)
- [ ] D3 — sector write-back ordering (3.8)
- [ ] M1/M5 — Rescale Slope/Intercept + MONOCHROME1 window-order (3.6)
- [ ] P1 — per-frame lazy pixmap cache (3.6)

### Phase 3 — Widget-level tests (3.4–3.7)
- [ ] `TagEditDialog` (3.4)
- [ ] `DicomTagTree` (3.5)
- [ ] `DicomImagePanel` (3.6)
- [ ] Sector wheels hit-testing (3.7)

### Phase 4 — Integration tests (3.8–3.13)
- [ ] File opening + recent files (3.9)
- [ ] Folder browsing + unsaved-edit guard (3.10)
- [ ] Tag editing integration (3.11)
- [ ] Saving (3.12)
- [ ] Application shell (3.13)

### Phase 5 — End-to-end scenarios (3.14)
- [ ] E2E-1 through E2E-8, in-process
- [ ] E2E-9 packaged-build smoke test, wired into the build scripts

### Phase 6 — Remaining deviation regression tests
Once each of the 14 `Deviation`-status requirements in [requirements/README.md](requirements/README.md) is fixed, its "Known deviation" section names exactly what changes — turn each into a passing assertion. Track against that list directly rather than duplicating it here.

### Phase 7 — Non-functional (Section 6)
- [ ] Performance regression guards (slider re-render count, large multi-frame load time)
- [ ] Fuzz/hostile-input battery (Section 6, security)
- [ ] Cross-platform run (Windows + macOS) of the full suite

---

## 5. Test data & fixture strategy

- **Synthetic datasets, not real patient data, anywhere in the suite.** Every fixture is built in-memory from `pydicom.Dataset()` / `pydicom.dataset.FileDataset()` with the minimum attributes each test needs. This keeps tests fast, deterministic, and license-clean.
- **A small fixture factory module** (planned, not written yet) providing composable builders: a bare minimal dataset, one with configurable `PhotometricInterpretation`/`BitsAllocated`/pixel array, one with a configurable `NumberOfFrames` + matching array shape, one with a synthetic Topcon-shaped `(3F93,101F)` private sequence (parametrized over RNFL/Macula/both/malformed), one with a tiny generated encapsulated-PDF payload (build via a minimal valid PDF byte string, not via PyMuPDF itself, to keep the fixture dependency-light), and one "malformed" family (missing preamble, comma-decimal DS, truncated file, non-DICOM bytes).
- **Real DICOM sample files are used only where synthetic data cannot substitute** — specifically, any test that depends on a real compressed transfer syntax (JPEG-family pixel data) exercising pydicom's optional pixel handler plugins. `pydicom`'s own bundled test data (`pydicom.data.get_testdata_file`) is the first choice here over hand-rolled compressed data.
- **Temp files** via `tmp_path` (pytest's built-in fixture) for every save/reload test — never write into the repository or `dist/`.
- **Fault injection** for D2's atomic-save regression test needs a way to make `Dataset.save_as` raise partway through a write; plan is a monkeypatched `save_as` wrapper that writes a partial file then raises, so the test can assert the *original* file is untouched — this is the one fixture that needs designing carefully before Phase 2 starts.
- **`QSettings` isolation** — every test that touches persisted settings (recent files, geometry) must run against an isolated `QSettings` scope (a temp-path-backed `QSettings.setPath` or an organization/application name unique to the test run), never the real `DicomViewer/DicomViewer` scope a developer's machine already has.

---

## 6. Cross-cutting / non-functional concerns

- **Headless Qt.** All widget/integration/E2E tests run under `QT_QPA_PLATFORM=offscreen` so the suite runs in CI with no display. Painting-dependent assertions (sector wheel hit-testing) still work under `offscreen`, since `QPainter` renders to an off-screen buffer regardless.
- **Platform-conditional tests.** SRS-004 (macOS file-open event) and parts of SRS-037 (macOS window lifecycle) describe macOS-specific behaviour; on other platforms these tests should assert the code path is *inert* rather than being skipped outright, per each requirement's own acceptance criteria. SRS-038's Windows-specific "Quit has no shortcut" caveat needs its own platform-conditional assertion.
- **Fonts.** SRS-010/SRS-021's Menlo-on-Windows deviation means any test asserting rendered font metrics (none currently planned) would be platform-fragile; avoid depending on actual glyph rendering anywhere in the suite.
- **Performance regressions.** Two specific guards, not a general benchmarking suite: (a) assert `array_to_qpixmap` (or its call count from the panel) is invoked once per frame per window/level change, not once per *all* frames — this is the direct check for whether **P1** has been fixed; (b) a load-time ceiling test for a synthetic large multi-frame dataset, to catch a regression back toward eager full-volume decoding (**P2**).
- **Security / hostile input.** The E2E-8 battery (Section 3.14) is the home for this: truncated files, non-DICOM bytes forced through `dcmread(force=True)`, a PDF-detected dataset with corrupted PDF bytes (targeting **S1**), and a private sector tag whose JSON payload is bytes with a VR of `UN` (targeting **S3**). This is a correctness/robustness battery, not a fuzzer — a true fuzzing harness (e.g. hypothesis-driven byte mutation against `dcmread`) is a reasonable future addition but is out of scope for this plan.
- **Dependency floor risk.** **code-review S2** notes `requirements.txt` pins floors only. The test suite should run in CI against both the floor versions and latest, at minimum for `pydicom` (given the `pydicom.pixel_data_handlers.util` relocation risk flagged in SRS-024) — this is a CI matrix decision, not a new test, but it needs deciding before Phase 4.

---

## 7. Testability changes worth making alongside the tests

Noted here because they affect how some of the Section 3 tests get written, not because they're additional test items:

- [ ] `DicomViewerApp._is_browsable()` and `_natural_key()` are already effectively pure — consider extracting them (or leaving as `@staticmethod`) so Phase 1 can unit-test them without constructing a `DicomViewerApp`.
- [ ] The atomic-save fix for **D2** should be written in a way that's fault-injectable (e.g. the temp-file-then-`os.replace` approach from the code review) — the regression test in Phase 2 is much simpler if the write step is a separately callable unit.
- [ ] Consider a thin seam around `QFileDialog`/`QMessageBox`/`QInputDialog` calls (already trivially monkeypatchable as `staticmethod`s on the Qt classes, but a single project-local wrapper module would make every integration test's monkeypatching more consistent and searchable).

---

## 8. Out of scope for this plan

- **Build & packaging scripts** (`setup.py`, `dicomviewer.spec`, `build_mac.sh`, `build_windows.bat`, `build_icons.py`) — covered by code-review findings B1–B4, not by an automated test suite. E2E-9 is the one exception: it smoke-tests the *output* of packaging, not the scripts themselves.
- **`SectorConfigDialog`** — dead code (never instantiated; see [requirements/README.md](requirements/README.md)). No coverage planned unless it is wired up, at which point it re-enters this plan at the Widget level alongside `TagEditDialog`.
- **Visual/pixel-perfect regression testing** of rendered output (e.g. screenshot diffing of the sector wheels or the image panel). The hit-testing and windowing-arithmetic tests in 3.6/3.7 cover correctness without needing image comparison, which is brittle across platforms and Qt versions.
- **Manual exploratory testing** and usability review — valuable, but not an automation deliverable.
- **Real patient data of any kind**, per Section 5.
