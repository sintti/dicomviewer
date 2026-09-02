# Q8 — `dicomviewer.spec` names pydicom hidden imports that no longer exist

**Severity:** Minor
**Category:** Code quality / Build

## Symptom

Running `pyinstaller dicomviewer.spec` on a machine with pydicom 3.x prints:

```
ERROR: Hidden import 'pydicom.encoders.native' not found
```

The build still completes and the packaged app runs, so the line is non-fatal
noise today — but it hides the fact that the spec's dependency assumptions are
out of date, and a future pydicom release will turn more of these names into the
same dead entries.

## Cause

`dicomviewer.spec` was written against pydicom 2.x. Its `all_hidden` list carries:

| Hidden import in spec | State in pydicom 3.0.2 |
|---|---|
| `pydicom.encoders` | Removed — replaced by `pydicom.pixels.encoders` |
| `pydicom.encoders.native` | Removed — replaced by `pydicom.pixels.encoders.native` |
| `pydicom.pixel_data_handlers` (+ `.numpy_handler`, `.pillow_handler`, `.util`) | Still importable but deprecated; scheduled for removal in a later 3.x |

The application itself only uses `pydicom.pixel_data_handlers.util.convert_color_space`
(`dicomviewer/compat.py`), and that via a `try`/`except` fallback path.

## Fix

- Drop `pydicom.encoders` and `pydicom.encoders.native`; if encapsulated-pixel
  encoding is ever needed in the frozen app, add `pydicom.pixels.encoders` and
  `pydicom.pixels.encoders.native` instead.
- Keep the `pixel_data_handlers` entries for now, but track pydicom's deprecation
  and move to the `pydicom.pixels` equivalents when the app's own import in
  `dicomviewer/compat.py` is updated.
- Consider replacing the hand-maintained list with `collect_submodules("pydicom")`,
  which `collect_all("pydicom")` in the spec already partly does.

## Verification

No automated test — this is a build-time diagnostic, not a runtime defect.
Confirmed by a clean `pyinstaller dicomviewer.spec` run on pydicom 3.0.2
(Python 3.14, PyInstaller 6.22.2) showing exactly one `Hidden import ... not found`
line for `pydicom.encoders.native`.
