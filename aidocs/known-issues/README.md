# Known issues

One file per defect / documented limitation in the DICOM Viewer. Every entry is **locked in by an
automated test** that asserts the post-fix target — see each file's *Verification* section.

**All of these are fixed except M4.** Each fix removed the `xfail` marker from its linked
test(s), so the suite now guards the fixed behaviour. The one remaining `xfail` is M4, deferred
because the SOPInstanceUID policy is a requirements decision rather than a code choice.

The two build-time entries are closed by different means. Q8 is guarded by a test —
`tests/test_packaging_spec.py` asserts the spec's hand-listed hidden imports against the
installed dependencies, which is the spec's *contents* rather than a build. Q9 needed a bundle
produced and launched on macOS and on Windows, which no source-run test can do; CI now does it on
every pull request, running the packaged-build smoke test `TC-E2E-09` against each frozen build,
and the first green run on `main` closed it.

Severity and category follow `aidocs/code-review.md`; the two `T*` entries and the `L-*`
limitations were surfaced or consolidated during test automation.

| ID | Severity | Category | Summary | Status |
|---|---|---|---|---|
| [D1](d1-unsaved-edits-discarded-without-prompt.md) | Critical | Data safety | Unsaved edits are discarded without a prompt on five of six switch/close paths | Fixed |
| [D2](d2-non-atomic-save-destroys-original.md) | Critical | Data safety | Save writes in place; a failure mid-write destroys the original file | Fixed |
| [D3](d3-sector-edit-silent-noop-and-desync.md) | Critical | Data safety | Sector edits can silently no-op, and a failed write-back desynchronises the wheel | Fixed |
| [M1](m1-rescale-slope-intercept-never-applied.md) | Major | Medical correctness | Rescale Slope/Intercept is never applied — stored window settings used in the wrong value space | Fixed |
| [M2](m2-palette-color-renders-as-grey-indices.md) | Major | Medical correctness | PALETTE COLOR images render as raw palette indices in grayscale | Fixed |
| [M3](m3-ybr-to-rgb-conversion-swallowed.md) | Major | Medical correctness | YBR→RGB is converted twice on pydicom 3, giving false colour | Fixed |
| [M4](m4-edited-dataset-keeps-sop-instance-uid.md) | Minor (policy) | Medical correctness | Edited datasets keep the original SOP Instance UID | Deferred |
| [M5](m5-window-applied-to-inverted-mono1.md) | Major | Medical correctness | The dataset's window settings are applied to inverted MONOCHROME1 data | Fixed |
| [P1](p1-wl-tick-rewindows-every-frame.md) | Major (performance) | Performance | Every window/level slider tick re-windows and re-encodes every frame in the series | Fixed |
| [P3](p3-float64-intermediates.md) | Minor (performance, non-gating) | Performance | float64 intermediates and an avoidable full buffer copy per windowing pass | Fixed |
| [Q3](q3-hardcoded-menlo-and-macos-glyph-tooltips.md) | Minor | Code quality | Menlo is hardcoded as the monospace face; tooltips hardcode macOS key glyphs | Fixed |
| [Q6](q6-na-rejected-for-integer-vrs.md) | Minor | Code quality | `n/a` is accepted for DS/FL/FD but rejected for the integer VRs | Fixed |
| [Q7](q7-save-on-unmodified-and-cli-non-path-arg.md) | Minor | Code quality | Save is offered on an unmodified file; a non-path CLI argument pops a dialog at startup | Fixed |
| [Q8](q8-stale-pydicom-hidden-imports-in-spec.md) | Minor | Code quality / Build | `dicomviewer.spec` lists pydicom hidden imports (`pydicom.encoders*`) removed in pydicom 3.x | Fixed |
| [Q9](q9-frozen-build-unverified-after-package-split.md) | Minor | Code quality / Build | The PyInstaller / py2app builds are unverified since the split into the `dicomviewer` package (one macOS-only resource-path defect found and fixed) | Fixed |
| [S1](s1-pdf-loop-unguarded-and-3d-array-unhandled.md) | Major | Stability | The PDF render loop is unguarded and leaks the document on any error; a 3-D array under one declared frame raises | Fixed |
| [S3](s3-sector-writeback-assigns-str-to-un-element.md) | Critical (compounds D2) | Stability / Data safety | Sector write-back always assigns `str` to an element the read path expects may hold `bytes` | Fixed |
| [T1](t1-tag-tree-populate-sq-iteration-unguarded.md) | Major | Stability | DicomTagTree.populate() iterates an SQ value unguarded, so an un-iterable sequence aborts the whole tree | Fixed |
| [T2](t2-filter-does-not-expand-ancestors-of-a-match.md) | Minor | Usability | DicomTagTree.filter() does not expand the ancestor chain of a matching descendant | Fixed |
| [L-SRS-008](l-srs-008-folder-list-stale-after-save-as.md) | Low (documented limitation) | Usability | Limitation: the folder sibling list is not rebuilt after Save As to another directory | Fixed |
| [L-SRS-014-017](l-srs-014-017-filter-not-reapplied-after-edit.md) | Low (documented limitation) | Usability | Limitation: an active tag filter is not re-applied after an edit | Fixed |
| [L-SRS-036](l-srs-036-quit-does-not-persist-geometry.md) | Low (documented limitation) | Usability | Limitation: File → Quit does not persist window geometry / splitter layout | Fixed |

> The phased implementation plan these fixes followed is in
> [`aidocs/FIX_PLAN.md`](../FIX_PLAN.md).

## Order the fixes were applied (from the code review's "What I would do first")

1. **D2** — make saving atomic (temp file + `os.replace`). Removes the one failure mode that destroys a patient file.
2. **D1** — call the unsaved-edit guard from `load_file()` and `closeEvent()`, not just folder nav.
3. **D3** — write-back before repaint; message when a wheel has no editable tag.
4. **M1** — apply Rescale Slope/Intercept before windowing.
5. **P1** — lazy, per-frame pixmap cache.
6. **S3** — preserve the `(3F93,1023)` element type on write (also defuses D2's realistic trigger).
