# Fix plan — known issues, in phases

Covers every entry in [`aidocs/known-issues/`](known-issues/README.md). Ordered by
risk reduction and by dependency, not by finding ID.

## How each fix is verified

The test suite already contains one `xfail(strict=True)` test per issue that asserts the
**post-fix** behaviour. The workflow for every fix is the same:

1. Implement the change in `main.py`.
2. Delete the `@pytest.mark.xfail(...)` decorator on the linked test(s) (listed per issue in
   `aidocs/known-issues/`).
3. Run `.venv/Scripts/python.exe -m pytest`. The un-xfailed test must pass and nothing else may
   regress. (A strict-xfail that starts passing without the marker removed also fails the suite —
   that is the intended tripwire.)
4. One issue per commit; commit message names the finding ID and the test(s) it flips.

Do **not** batch unrelated fixes into one commit — the value here is that each commit's diff is
exactly "code change + the xfail markers it earns".

---

## Phase 1 — Stop losing data (Critical)

The four data-safety issues. `D2 + S3` together close the file-destruction path; `D1` and `D3`
stop silent loss of user edits. Ship this phase before anything else; smoke-test on a real study
on Windows and macOS at the end of it.

| Step | Issue | Change | Flips |
|---|---|---|---|
| 1a | **D2** | In `_write_dataset()`, write to a temp file in the target's directory, then `os.replace()` onto the target; `unlink` the temp on any exception so the original is byte-for-byte unchanged. | `TC-SAVE-08` |
| 1b | **S3** | On reading `(3F93,1023)`, capture `was_bytes = isinstance(raw, bytes)`. On write, `json.dumps(...).encode()` when it was bytes, so the element keeps its VR (`UN`) and type. | `TC-SPANEL-11`, `TC-SAVE-15`, `TC-E2E-08[un_vr]` |
| 1c | **D3** | In `_edit_sector()`: attempt the JSON write **first**, repaint the wheel only on success. For the "no originating tag" branch, show an explicit "this wheel is not backed by an editable tag" message and do not repaint. | `TC-SPANEL-09`, `TC-SPANEL-10` |
| 1d | **D1** | Call `_confirm_discard_if_modified()` at the top of `load_file()` (return early if it aborts). Add a `closeEvent` override that calls `event.ignore()` when the guard aborts. | `TC-FOLDER-16` (5 params) |

**Sequencing / risk.**
- Do 1a and 1b together or 1b right after 1a — S3's failed write is D2's realistic trigger.
- 1d changes control flow through the most-used method in the app. Watch two traps: `_navigate()`
  already calls the guard (don't double-prompt — have it stop calling the guard once `load_file`
  does), and the startup `window.load_file(sys.argv[1])` path must not prompt when no dataset is
  loaded yet (the guard already no-ops when `_modified` is False, so this is fine, but verify).
- `TC-E2E-06` (folder browsing with an unsaved-edit interruption) must stay green through 1c/1d.

---

## Phase 2 — Stop showing wrong images (Medical correctness)

None of these crash; each produces a plausible-looking but clinically wrong image. `M1` first —
biggest impact, most isolated change.

| Step | Issue | Change | Flips |
|---|---|---|---|
| 2a | **M1** | Apply the modality transform once at load, before `_raw_frames` is built: `arr = slope * arr + intercept` (or `pydicom.pixels.apply_modality_lut(arr, ds)`). The file window and the sliders then both operate in rescaled (HU) units. | `TC-IMG-53` |
| 2b | **M2** | When `PhotometricInterpretation == "PALETTE COLOR"`, run `apply_color_lut(arr, ds)` at load and treat the result as RGB. In `array_to_qpixmap`, raise when a single-channel array is passed with `is_color=True` instead of greyscaling it. | `TC-IMG-52`, `TC-A2P-04` |
| 2c | **M5** | Read `WindowCenter`/`WindowWidth` **before** the MONOCHROME1 inversion (or invert alongside the data). Replace the `hasattr(x, "__iter__")` multi-value check with an explicit `isinstance(x, (MultiValue, list))` check so a bare `str` falls through to the AC-027-4 derived-window path. | `TC-IMG-08`, `TC-IMG-14` |
| 2d | **M3** | Move the YBR→RGB conversion import to module scope with a `pydicom.pixels` fallback; on conversion failure show an in-place error instead of `except: pass`. | `TC-IMG-51` (version-dependent xfail) |
| 2e | **M4** | **Decision required — not just code.** Either: generate a new `SOPInstanceUID` on first modification and record the original in a derivation sequence; or document an explicit in-place-correction policy in the README and delete `TC-SAVE-16`. Route to the requirements owner. | `TC-SAVE-16` |

**Sequencing / risk.** 2a touches `_auto_window` — coordinate with P3 (Phase 4) which also does.
After 2a–2c the whole windowing pipeline has moved; re-verify the §3.3 rendering-math tests and
the §3.6 image-panel tests as a block.

---

## Phase 3 — Robustness against bad input (Stability)

| Step | Issue | Change | Flips |
|---|---|---|---|
| 3a | **S1** | Use `with fitz.open(...)` so the document always closes; wrap the per-page rasterise in `try/except` so one bad page shows an in-place message and the load proceeds. Detect the 1-declared-frame / 3-D-array rank mismatch the same way the `>1` case is handled. | `TC-IMG-45`, `TC-IMG-21` |
| 3b | **T1** | Wrap the SQ child-iteration in `DicomTagTree.populate()` in the same per-element `try`; on failure render the element as a single non-expandable row and continue. | `TC-TREE-10` |
| 3c | **T2** | When a row matches the filter, walk its `parent()` chain calling `setExpanded(True)` on every ancestor. | `TC-TREE-19` |

Independent of the other phases; can be done any time after Phase 1.

---

## Phase 4 — Performance

| Step | Issue | Change | Flips |
|---|---|---|---|
| 4a | **P1** | Make the pixmap cache lazy and per-frame: a window/level change re-windows only the displayed frame (exactly one `array_to_qpixmap` call per slider tick). | `TC-IMG-35` |
| 4b | **P3** | Use `np.float32` intermediates in `array_to_qpixmap`; drop the `float` cast in `_auto_window` (it only feeds `.min()`/`.max()`). | `TC-A2P-06` |

**Sequencing.** 4a is the largest single refactor (frame/cache handling in `DicomImagePanel`). Do
it after Phase 2 so the windowing math is settled and you are not re-validating it twice. 4b is a
few lines and can ride along with 2a or 4a.

---

## Phase 5 — Polish and documented limitations (Low)

Batch these; low individual risk.

| Issue | Change | Flips |
|---|---|---|
| **Q3** | `QFontDatabase.systemFont(FixedFont)` for the tag tree; build tooltip key hints from `QKeySequence.toString(NativeText)`. | `TC-TREE-04`, `TC-SHELL-11` |
| **Q6** | Add the `_is_na → NA_VALUE` short-circuit to the integer branch of `parse_edit_str`, matching the float branch. | `TC-PARSE-12` |
| **Q7** | Gate `save_action.setEnabled(...)` on `_modified` (or make Save a no-op when unmodified); guard the first `sys.argv` entry with `os.path.isfile` in `main()`. | `TC-SAVE-04`, `TC-OPEN-27`, `TC-E2E-11` |
| **L-SRS-008** | Have Save As rescan the new containing folder (call `_scan_folder` from `_write_dataset` on a path change), or invalidate the indicator/targets. | `TC-FOLDER-09` |
| **L-SRS-014/017** | Re-apply the current filter string at the end of `_on_edit_requested()`. | `TC-EDIT-04` |
| **L-SRS-036** | Route File → Quit through `close()`, or persist settings in an `app.aboutToQuit` handler. | `TC-SHELL-05` (non-strict) |

---

## Not in scope here

- **TC-E2E-09** (packaged-build cold-launch smoke) stays a manual / packaging-CI check — no build
  output or display in the test environment.
- The code review's suggestion to **split `main.py` into modules** was orthogonal
  to these fixes and has since been done: the application is now the
  `dicomviewer` package and `main.py` is only the launcher.

## Rough effort

| Phase | Estimate |
|---|---|
| 1 — data safety | 1–2 days + manual smoke |
| 2 — medical correctness | 2–3 days (+ M4 decision, external) |
| 3 — stability | ~1 day |
| 4 — performance | 1–2 days (P1 is the bulk) |
| 5 — polish | ~1 day |
