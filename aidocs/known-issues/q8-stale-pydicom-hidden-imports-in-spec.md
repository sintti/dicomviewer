# Q8 — `dicomviewer.spec` names pydicom hidden imports that no longer exist

**Severity:** Minor
**Category:** Code quality / Build
**Status:** Fixed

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
| `pydicom.encoders` | Deprecation shim only — its `__getattr__` warns and redirects to `pydicom.pixels`; `# TODO: remove module in v4.0` |
| `pydicom.encoders.native` | Removed — replaced by `pydicom.pixels.encoders.native` |
| `pydicom.pixel_data_handlers` (+ `.numpy_handler`, `.pillow_handler`, `.util`) | Still importable but deprecated; scheduled for removal in a later 3.x |

Only `pydicom.encoders.native` is gone outright, which is why the build printed
exactly one not-found line rather than two. `pydicom.encoders` still imports,
so it was the quieter of the two problems and the one a build log could not
have revealed.

The application itself only uses `pydicom.pixel_data_handlers.util.convert_color_space`
(`dicomviewer/compat.py`), and that via a `try`/`except` fallback path.

## Fix

Applied:

- Dropped `pydicom.encoders` and `pydicom.encoders.native`. The application does
  not encode pixel data at all; if the frozen app ever needs to, the
  replacements are `pydicom.pixels.encoders` and `pydicom.pixels.encoders.native`,
  and the spec comment says so.
- Kept the `pixel_data_handlers` entries, which still resolve. They move to the
  `pydicom.pixels` equivalents when the app's own import in
  `dicomviewer/compat.py` does.

Not done, deliberately: replacing the hand-maintained list with
`collect_submodules("pydicom")`. It would end this class of rot, but it trades a
list that states what the app needs for one that sweeps in whatever pydicom
ships, and the verification below makes the rot loud instead. Worth revisiting
only if the list grows.

## Verification

`tests/test_packaging_spec.py` (TC-SPEC-01 … TC-SPEC-03) parses `all_hidden`
out of the spec with `ast` — the spec cannot be executed here, since it imports
PyInstaller, which is a build-machine dependency — and asserts that every
hand-listed name imports against the installed dependencies. A name a future
pydicom release removes now fails the suite rather than degrading to a build-log
line nobody reads.

TC-SPEC-03 names the two removed entries explicitly, because
`pydicom.encoders` still imports as a shim and would otherwise pass TC-SPEC-02
while remaining wrong to ship.

The *build* was a separate concern from the spec's contents, tracked as Q9;
CI now builds and launches every frozen layout, and Q9 is closed. The original diagnostic was a clean
`pyinstaller dicomviewer.spec` run on pydicom 3.0.2 (Python 3.14,
PyInstaller 6.22.2) showing exactly one `Hidden import ... not found` line for
`pydicom.encoders.native`; the next build under Q9 should show none.
