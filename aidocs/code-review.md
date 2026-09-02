# DICOM Viewer — Code Review

**Scope:** whole repository at commit `e10dfd5` (branch `main`)
**Focus:** code quality, performance, security
**Method:** source reading only — dependencies were not installed in the review environment, so nothing here was confirmed by running the app.

| | |
|---|---|
| `main.py` | 1,871 lines, single module |
| Tests | none |
| Stack | PyQt6 · pydicom · numpy · PyMuPDF |

**Findings:** 3 critical · 12 major · 12 minor

> **Note on file references.** This document was written against commit
> `e10dfd5`, when the whole application was a single 1,871-line `main.py`, and
> its `main.py:<line>` citations are preserved as the record of that analysis.
> The code now lives in the `dicomviewer` package; see the project structure in
> [../README.md](../README.md) for where each area moved, or
> [requirements/](requirements/), whose sources name the current modules.

---

## Verdict

The rendering and parsing code is defensive in the right places. The tag tree survives malformed elements element-by-element, the sector detection tolerates missing keys, and the `n/a` workaround for device private tags is documented rather than hidden. Naming is descriptive, comments explain *why* rather than *what*, and the section banners make a 1,800-line module navigable.

That care stops at the write path. Three separate routes discard a user's unsaved edits without asking, and `save_as` truncates the original patient file in place with no temp file and no backup.

Two medical-correctness gaps stand out: Rescale Slope/Intercept is never applied, so the file's own window settings are applied in the wrong value space on CT; and PALETTE COLOR images render as raw palette indices. Both produce a plausible-looking but wrong image, which is the worst failure mode for a viewer.

Performance has one dominant problem — every window/level slider tick re-windows *every* frame — and everything else is comfortably fast enough.

---

## Data safety (3 critical)

These destroy work the user has already done, silently. I would fix all three before the next build ships.

### D1 — Unsaved edits are discarded without a prompt on four of five open paths, and on quit

`main.py:1652` · `1547` · `1781` · `1795` · `1835` · `1814` — **Critical**

`_confirm_discard_if_modified()` exists and is correct, but it is called from exactly one place: `_navigate()` at `main.py:1648`. The Open dialog, the Recent Files menu, drag & drop, and the macOS `FileOpen` event all call `load_file()` directly, which resets `self._modified = False` and moves on. `closeEvent()` saves the window geometry and never looks at `_modified` at all — so Cmd/Ctrl+Q on a file with pending sector edits loses them with no dialog.

The user has no way to tell this happened: the `•` in the title bar simply disappears along with the edits.

**Fix:** guard the entry point, not the callers. Add the check at the top of `load_file()`, and add a `closeEvent` override that calls `_confirm_discard_if_modified()` and calls `event.ignore()` when it returns `False`.

### D2 — Save truncates the original file in place; a failure mid-write destroys the source

`main.py:1733–1740` — **Critical**

`self._dataset.save_as(path)` opens the patient's original file for writing and truncates it. If the write raises partway through — a full disk, a dropped network share, an element that pydicom refuses to encode (see [S3](#s3--sector-write-back-always-assigns-str-to-an-element-the-read-path-expects-may-hold-bytes), which makes this realistically reachable) — the `except` shows a dialog, but the original file is already gone. There is no backup and no undo.

For a tool whose whole purpose is editing acquired clinical data, this is the highest-consequence defect in the codebase.

**Fix:** write to a temp file in the same directory, then `os.replace()` onto the target — atomic on both Windows and POSIX. Delete the temp file in an `except` so a failed save leaves the original untouched.

```python
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
os.close(fd)
try:
    self._dataset.save_as(tmp)
    os.replace(tmp, path)          # atomic
except Exception as e:
    os.unlink(tmp)                 # original never touched
    ...
```

### D3 — Sector edits can silently no-op, and a failed write-back desynchronises the wheel

`main.py:1221–1250` — **Critical**

`_edit_sector()` updates the wheel first, then attempts the write-back. Two things go wrong:

1. When `item_idx is None or not json_keys or sector_idx >= len(json_keys)` it returns early — no write, no `data_modified` signal, and **no message**. The wheel shows the new number, the title bar shows no `•`, and the user has every reason to believe the edit took.
2. When the write-back does run but raises, the warning dialog appears while the wheel keeps the new value. The display and the dataset now disagree, and the next save writes the old value back.

**Fix:** attempt the write-back first and only repaint the wheel once it succeeds. Make the early return an explicit "this wheel isn't backed by an editable tag" message rather than a silent `return`.

---

## Medical correctness (5)

A viewer that renders the wrong pixels convincingly is worse than one that refuses to render. Each of these produces an image that looks fine and isn't.

### M1 — Rescale Slope/Intercept is never applied, so stored window settings are used in the wrong value space

`main.py:251–268` · `543–556` — **Major**

`RescaleSlope` and `RescaleIntercept` do not appear anywhere in the file. `array_to_qpixmap()` windows raw stored pixel values, while the `WindowCenter` / `WindowWidth` read from the dataset at `main.py:545` are — by the DICOM standard — expressed in *rescaled* output units. On CT, where intercept is typically `-1024`, a stored window of "center 40, width 400" (soft tissue in Hounsfield units) gets applied to values around 1064, which lands far outside the intended range. The image renders, and it is wrong.

The same omission means `VOILUTFunction`, Modality LUT sequences and `SIGMOID` windowing are unhandled.

**Fix:** apply `slope * arr + intercept` once, at load, before storing into `_raw_frames` — then the file's window values and the sliders both operate in the correct space. pydicom ships `apply_modality_lut` for exactly this.

### M2 — PALETTE COLOR images render as raw palette indices in grayscale

`main.py:515` · `251–260` — **Major**

`_is_color` is set by exclusion — anything that isn't `MONOCHROME1/2` is treated as colour (`main.py:515`). For `PALETTE COLOR`, `pixel_array` returns 2-D palette *indices*, and the colour LUT is never applied. That array then takes the colour branch of `array_to_qpixmap()`, where `arr8.shape[2] == 3` is false, so it falls through to `Format_Grayscale8` and the palette index values are painted as brightness. Nothing raises; the user just sees a strange grayscale image.

**Fix:** branch on the photometric interpretation explicitly. Run `apply_color_lut(arr, ds)` for `PALETTE COLOR` before the array reaches the renderer, and treat the result as RGB.

### M3 — YBR→RGB conversion failure is swallowed, and it imports the legacy pydicom path most likely to break

`main.py:517–522` — **Major**

The `convert_color_space` call is wrapped in `except Exception: pass`. The import itself is inside the `try` — and it targets `pydicom.pixel_data_handlers.util`, the module relocated to `pydicom.pixels` in pydicom 3. Since `requirements.txt` pins only `pydicom>=2.4.0`, a fresh install picks up pydicom 3, the import path deprecates or disappears, and every YBR-encoded image (most JPEG-compressed ultrasound and endoscopy) silently renders with inverted-looking colours. The `pass` guarantees the user never learns why.

**Fix:** import at module scope with an explicit fallback between the two paths, and on failure show the conversion error in the image label instead of swallowing it.

### M4 — Edited datasets keep the original SOP Instance UID

`main.py:1733` · `1221–1250` — **Minor**

Saving a modified dataset writes new content under the original `SOPInstanceUID`. Two datasets now exist in the world with the same UID and different measurement values, which the DICOM data model treats as impossible — a PACS may de-duplicate them, and which of the two wins is undefined.

This is a policy decision rather than a bug, but it should be a deliberate one for a tool that writes clinical measurements back. There's also no de-identification path, worth noting for a viewer likely to be used on exported studies.

**Fix:** on first modification, generate a new `SOPInstanceUID` and record the original in the Source Image / Derivation sequence — or, if edits are meant to be corrections in place, document that decision in the README so it isn't accidental.

### M5 — The dataset's window settings are applied to inverted MONOCHROME1 data

`main.py:525–526` · `546–553` — **Major**

The MONOCHROME1 inversion (`arr = arr.max() - arr`, line 526) runs *before* `WindowCenter` and `WindowWidth` are read from the dataset at line 547. The device recorded that window against the stored values; it is then applied to their inverse, so every MONOCHROME1 image opens at the wrong window. The auto-derived fallback is unaffected, because it is computed from the already-inverted array — meaning a file that omits the window attributes displays better than one that supplies them.

Two smaller faults in the same block. The inversion uses `arr.max()` over the *whole* array, before frame splitting, so on a multi-frame series every frame is inverted against a global maximum rather than its own. And the multi-value test at line 551 is `hasattr(wc, "__iter__")`, which a `str` satisfies — a `WindowCenter` arriving as the string `"128.0"` (quite possible on a `force=True` read) takes the multi-value path and silently yields `float("1")` = 1.0, with no exception to trigger the fallback.

**Fix:** read the window values before applying the MONOCHROME1 inversion, or invert the window alongside the data. Test for `MultiValue`/`list` explicitly rather than for iterability.

---

## Performance (4)

One of these is worth fixing today; the rest are worth knowing about.

### P1 — Every window/level slider tick re-windows and re-encodes every frame in the series

`main.py:646–650` · `684–694` — **Major**

`_on_wc_changed` and `_on_ww_changed` both call `_rebuild_pixmaps()`, which runs `array_to_qpixmap()` over the whole of `_raw_frames` — then `_update_display()` uses exactly one of the results. Dragging the Center slider across a 200-frame OCT volume performs tens of thousands of full-frame windowing passes for 200 visible frames' worth of value. The UI thread does all of it, so the slider stutters and the app appears hung.

The same eager list is the memory story: each frame is held twice, once as a numpy array and once as a QPixmap, for the lifetime of the file.

**Fix:** make the pixmap cache lazy and per-frame. Replace the list with a dict keyed by frame index, clear it on a window/level change, and build only the frame `_update_display()` is about to draw. This removes the loop entirely and cuts steady-state memory roughly in half.

### P2 — No cap on decoded frames or rendered PDF pages, and it all happens on the UI thread

`main.py:589–617` · `1551` · `526` — **Major**

`_load_pdf()` renders every page at 2× scale and appends each to `_raw_frames`; a 500-page encapsulated report at 2× is several gigabytes of RGB before a single pixmap is built. `dcmread()` is called without `defer_size`, so pixel data is fully materialised even when the user only wants the tag tree, and `ds.pixel_array` will happily attempt whatever `Rows × Columns × NumberOfFrames` the header declares.

Every one of these runs synchronously on the UI thread with no progress indication, so a large study looks like a freeze.

**Fix:** render PDF pages on demand (keep the `fitz.Document` open, rasterise the current page) rather than up front. Pass `defer_size="1 KB"` to `dcmread` for the tag tree. Add a sanity cap on declared pixel dimensions before touching `pixel_array`, and move decode off the UI thread with a `QThreadPool` worker.

### P3 — float64 intermediates and an avoidable full buffer copy per frame

`main.py:263` · `257–266` · `625` — **Minor**

`arr.astype(float)` promotes to float64 — 8 bytes per pixel where float32 is ample for an 8-bit output. On a 4096 × 4096 mammogram that's an extra 134 MB of transient allocation per windowing pass, which compounds directly with P1. `_auto_window()` does the same at line 625 purely to call `.min()` and `.max()`, which don't need the cast at all. `arr8.tobytes()` then copies the whole array again before `QImage` even sees it.

**Fix:** `astype(np.float32)` in `array_to_qpixmap`; drop the cast in `_auto_window` and cast the two scalars instead. Build the `QImage` over `arr8.data` rather than `tobytes()` — keeping the existing `img.copy()`, which is what makes that safe.

### P4 — The tag filter walks the entire tree on every keystroke

`main.py:355–379` · `300–345` — **Minor**

`filter()` recurses the full tree and touches every column of every row per character typed, and `populate()` builds every sequence item eagerly at load. For a structured report with deeply nested sequences this is a visible stall while typing. The recursion in both is also unbounded — a pathologically nested dataset would hit Python's recursion limit rather than being rejected.

**Fix:** debounce the filter behind a ~150 ms single-shot `QTimer`, and populate sequence children lazily on `itemExpanded`. Both are small, local changes.

---

## Security & privacy (4)

The threat model is a malformed or hostile file arriving on a CD, a USB stick or a PACS export — the normal way DICOM enters a workstation. The app opens anything it is handed.

### S1 — The PDF render loop is unguarded and leaks the document on any error

`main.py:604–611` — **Major**

The whole page loop sits outside any `try`. Any failure inside it — a malformed page, a PyMuPDF error on hostile input — propagates up through `load_dataset()` and `load_file()` and out of a Qt signal handler, where the behaviour is a traceback to a console that a windowed build doesn't have. It also aborts the rest of the load: sector detection, the status bar and the recent-files update never run for that file. And `doc.close()` at line 611 is skipped on any exception in the loop, leaking the MuPDF document.

The reshape at line 608 hardcodes three channels. That is safe *only* because `get_pixmap` is called without a `colorspace` argument and PyMuPDF therefore defaults to RGB — an undocumented coupling that breaks the moment a colour space is passed or that default changes.

**Fix:** wrap the loop in `with fitz.open(...) as doc:` and catch per-page failures so one bad page doesn't lose the whole document. Use `pix.n` in the reshape rather than relying on the default.

### S2 — Unbounded C-parser attack surface with floors-only dependency pins and no lockfile

`requirements.txt` · `main.py:1556` · `598` — **Major**

Every file the user opens reaches `dcmread(force=True)`, then optionally `pixel_array` (which may dispatch into Pillow or pylibjpeg C decoders) and `fitz.open()` — MuPDF, a C PDF parser with a long CVE history. That's a reasonable amount of native code to point at untrusted input, and none of it is sandboxed.

The mitigation that's missing is dependency hygiene: `requirements.txt` specifies floors only (`>=`), there is no lockfile, and the frozen py2app/PyInstaller bundles embed whatever versions happened to be on the build machine — permanently, with no update path for the deployed `.app` or `.exe`.

**Fix:** add a hash-pinned `requirements.lock` used by both build scripts, so a build is reproducible and you can tell which PyMuPDF a given shipped binary contains. Add `pip-audit` to the build as a gate.

### S3 — Sector write-back always assigns `str` to an element the read path expects may hold `bytes`

`main.py:1243–1246` · `1276–1279` · `1332–1336` — **Major** · ⚠️ *unverified*

Both read sites accept either type — `json.loads(raw if isinstance(raw, str) else raw.decode())` — which is a clear signal that this element does arrive as `bytes` in the wild. Private tags with no dictionary entry are read with VR `UN`, whose value is a bytes buffer. The write path is unconditional: `json_elem.value = json.dumps(data)`, always a `str`. Writing a `str` into a `UN`/`OB` element is likely to fail at encode time during `save_as` — which, combined with D2, is precisely how a mid-write failure destroys the original file.

I could not run this against a real Topcon file, so treat the failure mode as unconfirmed — the type asymmetry itself is plain in the code.

**Fix:** round-trip the original type: capture `was_bytes = isinstance(raw, bytes)` on read, and write `payload.encode()` back when it was. A regression test with a synthetic `UN`-VR dataset would pin this down in minutes.

### S4 — Full file paths persisted to the registry / plist, and shown in the status bar

`main.py:1746–1760` · `1582–1585` — **Minor**

The recent-files list stores absolute paths via `QSettings` — plaintext in the Windows registry or a macOS plist, outside any clinical audit trail and readable by any process running as that user. DICOM export filenames routinely embed patient names and accession numbers. The status bar prints the full path for shoulder-surfing distance too.

**Fix:** offer a "don't remember recent files" preference (some sites will require it), and show the basename in the status bar with the full path in a tooltip — which is what the Recent menu already does correctly at line 1779.

---

## Code quality (7)

The code reads well. These are the structural things that will bite as it grows.

### Q1 — 1,871 lines in one module with no tests, despite substantial pure logic

`main.py` — **Major**

Six functions are pure, non-trivial, and testable today without instantiating Qt: `parse_edit_str`, `_lenient_float`, `format_value`, `_natural_key`, `array_to_qpixmap`, and the two `_try_auto_*` static methods. The sector detection in particular encodes real domain assumptions — clockwise key order, the `[2] + rest` item probe order at `main.py:1266`, the `n/a` handling — that nothing currently protects against a refactor.

**Fix:** split into a package — `dicom_io` (read/write/parse), `rendering` (windowing, PDF), `sectors` (detection + write-back), `widgets`, `app`. Then put pytest on the free-standing functions first; that alone covers the parts most likely to be wrong.

### Q2 — `element._value` writes bypass pydicom on a private attribute

`main.py:118–124` — **Major**

The comment explains the need well — devices really do write `n/a` into numeric private tags, and pydicom's validation rejects it. But `element._value = value` depends on a private attribute that carries no compatibility guarantee, under a `pydicom>=2.4.0` floor that permits pydicom 3 and beyond. When it breaks it will break quietly, on the write path, in the field.

**Fix:** add an upper bound (`pydicom>=2.4,<4`) and one unit test that asserts the `n/a` round-trip still works — so a dependency bump fails in CI rather than on a clinician's workstation.

### Q3 — Menlo is hardcoded as the monospace face; it doesn't exist on Windows

`main.py:189` · `205` · `296` · `1043` — **Minor**

`QFont("Menlo", 12)` is macOS-only. On the Windows build Qt substitutes the default proportional UI font without complaint, so the tag tree — where column alignment of hex tags is the entire point — loses its alignment. The `⌘O` and `⌥←` glyphs in the toolbar tooltips (`main.py:1498`, `1512`) are shown to Windows users too.

**Fix:** one module-level `MONO_FONT = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)` used at all four sites, and build the shortcut hints from `QKeySequence.toString(NativeText)`.

### Q4 — `SectorPanel` reaches into the wheel widgets' private state

`main.py:1213` · `1219` · `1227` — **Minor**

`self._rnfl_widget._sector_labels[i]` and `widget._values[sector_idx]` cross a class boundary into underscore-prefixed attributes. Since `_SectorBase` already owns `set_values()`, the read side just needs the matching accessors — and adding them is what would let `set_values` validate or normalise later without breaking the panel.

**Fix:** add `values()` and `sector_label(i)` to `_SectorBase` / `RNFL12Widget`.

### Q5 — Bare `QPainter(self)` with a manual `p.end()` in both `paintEvent`s

`main.py:820–850` · `920–992` — **Minor**

Both wheels construct a painter, do a hundred lines of drawing, and call `p.end()` at the bottom. An exception anywhere in between — a malformed value reaching `f"{v:.0f}"`, say — leaves the painter attached to the widget, which Qt reports as `QPainter::begin: A paint device can only be painted by one painter at a time` and can escalate to a crash on repaint.

**Fix:** `with QPainter(self) as p:` — PyQt6 supports the context manager and it ends the painter on any exit path.

### Q6 — `n/a` is accepted for DS/FL/FD but rejected for the integer VRs

`main.py:127–142` · `118–124` — **Minor**

`parse_edit_str()` handles the `n/a` marker in the `DS/FL/FD` branch only; the integer branch is a plain `int(p)`, so typing `n/a` into an `IS` tag raises and shows "Could not parse value". Meanwhile `_set_element_value()` is written to accept `n/a` for the whole of `NUMERIC_VRS`, integers included — the two functions disagree about the same rule.

**Fix:** apply the `_is_na` check in the integer branch too, so the parse side matches the assignment side.

### Q7 — Assorted small things

`main.py:1864` · `1583` · `1830` · various — **Minor**

- **Launch argument** — `main()` passes `sys.argv[1]` straight into `load_file()` with no check that it is a path at all, so any non-path argument pops a "File Not Found" dialog on startup. The commonly cited case is a macOS `-psn_0_…` process-serial argument; that specific scenario is unconfirmed, since modern macOS no longer passes `-psn` and `argv_emulation` is False here. Guard with `os.path.isfile` regardless.
- **Save on an unmodified file** — `save_action` is enabled unconditionally after load (`main.py:1577`), so Ctrl+S on an untouched file re-encodes and rewrites the original for no reason. Gate it on `_modified`.
- **Local import in an event handler** — `from PyQt6.QtCore import QEvent` sits inside `DicomApplication.event()`. Application-level events are low-volume so the cost is negligible, but it belongs at module scope with the other Qt imports.
- **Swallowed exceptions** — roughly fifteen `except Exception` blocks ending in `pass` or `continue`. Several are the right call for per-element resilience in `populate()`; the ones at `main.py:521`, `1078`, `1278` and `1340` hide failures the user would want to know about. Narrowing them, or logging, would make field diagnosis possible.

---

## Build & packaging (4)

### B1 — `build_windows.bat --onefile` does not produce a single-file executable

`build_windows.bat:44–58` · `dicomviewer.spec:76` · `README.md` — **Major**

The script invokes `pyinstaller dicomviewer.spec --onefile --windowed --name "DICOM Viewer"`. When PyInstaller is given a `.spec` file it ignores build-shaping options like these — recent versions warn, some error out — because the spec is authoritative. And the spec hardcodes `exclude_binaries=True` with a `COLLECT` step, which is the folder layout by construction. Both branches of the script therefore emit the same folder build, while the README documents `dist\windows\DICOM Viewer.exe` as the single-file output. It never appears.

**Fix:** either add a second spec for the one-file layout and select between them in the batch file, or have `dicomviewer.spec` read an environment variable and switch `exclude_binaries` / `COLLECT` accordingly.

### B2 — `build_icons.py` depends on packages no requirements file declares

`build_icons.py:12–17` — **Minor**

It imports `PIL` and `PyQt6.QtSvg`. Pillow appears in none of the three requirements files, so a contributor following the README hits an `ImportError` the first time they touch the icon.

**Fix:** add `requirements-dev.txt` with `-r requirements.txt` plus `Pillow`, and reference it from the icon section of the README.

### B3 — The README's icon instructions describe a state the repo isn't in

`README.md` · `setup.py:63` · `dicomviewer.spec:89` — **Minor**

Both "Optional: set a custom icon" sections tell the reader to uncomment an `iconfile` / `icon` line — but both are already set and uncommented (`"iconfile": "icon.icns"` and `icon="icon.ico"`), and they point at files named `icon.*`, not the `DicomViewer.icns` / `DicomViewer.ico` the README names. The instructions can't be followed as written.

**Fix:** replace both sections with a single line: edit `icon.svg` and run `python build_icons.py` — which is what the repo actually supports, and is already documented in that script's docstring.

### B4 — UPX compression on a medical desktop binary, and no CI or license

`dicomviewer.spec:82` · `104` — **Minor**

`upx=True` on both `EXE` and `COLLECT`. UPX-packed executables are one of the most reliable antivirus false-positive triggers on Windows, and an unsigned, UPX-packed `.exe` arriving at a hospital endpoint is likely to be quarantined. The saved disk space is not worth that conversation.

Separately: no CI workflow, no linter or formatter config, and no LICENSE file in a repo that ships build scripts for public distribution.

**Fix:** set `upx=False` and plan for code signing on both platforms. Add a minimal GitHub Actions job running ruff plus the tests from Q1.

---

## What I would do first

Ordered by consequence per unit of effort. The first three are each a contained change to a single method.

1. **Make saving atomic** — temp file plus `os.replace` in `_write_dataset`. Roughly ten lines, and it removes the one failure mode that destroys a patient file. *(D2)*
2. **Guard unsaved edits at `load_file` and `closeEvent`** — the prompt already exists and is correct; it just needs to be called from the entry point rather than from one caller. *(D1)*
3. **Fix the sector write-back ordering** — write first, repaint second, and say something when the wheel has no editable tag behind it. *(D3)*
4. **Apply Rescale Slope/Intercept before windowing** — the one change that makes CT and other rescaled modalities display correctly at all. *(M1)*
5. **Make the pixmap cache lazy and per-frame** — turns the window/level sliders from unusable to instant on multi-frame series, and halves resident memory. *(P1)*
6. **Add pytest over the pure functions, then split the module** — parsing, sector detection and the `n/a` handling first; they carry the domain assumptions and nothing protects them today. *(Q1, Q2, S3)*

---

*Findings were established by reading the source. Dependencies were not installed in the review environment, so nothing here was confirmed by running the app. S3 is marked unverified because its failure mode depends on the VR a real Topcon file assigns to `(3F93,1023)`. Line references are against commit `e10dfd5`.*
