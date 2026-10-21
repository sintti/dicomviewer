# SRS-016 — Report file identity and size in the status bar

| Field | Value |
|---|---|
| **ID** | SRS-016 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall display, in the status bar, the path of the loaded file, its
size in bytes, and the number of top-level elements it contains, and shall
refresh that display after the file is saved.

## Rationale

Byte size and element count are the two quickest sanity checks on whether a file
is what the user expected, and the path disambiguates files with identical
names in different folders.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-016-1 | After a successful load the status bar reads `<path>   |   <size> bytes   |   <count> top-level tags`. |
| AC-016-2 | The size is the file's size on disk, formatted with thousands separators. |
| AC-016-3 | The count is the number of top-level elements in the main dataset, excluding elements nested inside sequences and excluding the file meta information group `(0002,xxxx)`. |
| AC-016-4 | After a successful save the status bar is refreshed from the saved file, so the size reflects what was just written. |
| AC-016-5 | Before any file is loaded the status bar is empty. |
| AC-016-6 | When a view could not show the loaded file (SRS-007 AC-007-6), the status bar continues `   |   Could not show: <views> (Help → Recent Problems)`. When the file's size cannot be read after it was opened, the size reads `size unknown`. |

## Traceability

- Implemented by `DicomViewerApp.load_file` and `DicomViewerApp._write_dataset`.
- Privacy consideration: the full path is displayed, which may expose patient identifiers embedded in file names. See code review finding S4.
