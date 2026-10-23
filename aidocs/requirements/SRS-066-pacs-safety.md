# SRS-066 — Say where each image came from, never show one cut short, and end the PACS session when idle

| Field | Value |
|---|---|
| **ID** | SRS-066 |
| **Category** | PACS |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/document.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/slot.py`, `dicomviewer/app/window.py`, `dicomviewer/app/pacs.py`, `dicomviewer/pacs/retrieve.py`, `dicomviewer/render/limits.py`, `dicomviewer/compat.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/ui/pacs.py` |
| **Status** | Implemented |

## Requirement

The system shall show, in the status bar and in each slot's header, where
the open file came from (a local file, or the PACS server it was retrieved
from); shall never draw an image whose pixel data is shorter than its header
describes, saying instead that it is incomplete; and shall end the PACS
session after a set time without activity, closing and deleting every
retrieved image and clearing the search results.

## Rationale

Step 22 of the UI redesign plan ("Safety and errors"): "As a user working
with patient data, I want the app to show where each image came from and to
fail clearly, so that I can trust what is on screen."

**Source.** A file opened from disk is a *Local file*; one retrieved from a
PACS (SRS-064, SRS-065) is *PACS: <server name>*, the server recorded with
its study's folder when it was retrieved. The source is shown at the left
of the status bar for the active slot's file, and at the right end of each
slot's header (and in its accessible name), so slots side by side from
different places can be told apart.

**Not for diagnostic use.** While a file is open the status bar's right
end says *Not for diagnostic use*. Whether the viewer is for diagnosis is
an open question for the product owner (`aidocs/design/PACS_ACCESS.md`
§4.5); until it is answered the viewer says it is not. The text is one
constant, `INTENDED_USE_NOTICE` in `app/file_io.py`, set empty to say
nothing.

**An image cut short.** A retrieve opens only whole series (SRS-064). A
file cut short some other way, by a copy or a transfer that stopped, can
still be read, its last element ending early. Uncompressed pixel data
shorter than the header describes (pydicom's expected length, by rows,
columns, frames, samples and bits) is not decoded; the image area says
"This image is incomplete: the file holds N bytes of pixel data where its
header describes M …", and the tags are shown. More data than needed is
drawn as before. Compressed data is left to its decoder, which fails on a
cut-off frame. The check is in `prepare_image`, which the image panel,
the open path and the strip's previews all use.

**Session.** The PACS session starts with the first search that answers,
or the first retrieve, and lasts while the user works: each click, key or
scroll anywhere in the viewer starts the time again. After the set minutes
without one (and not during a retrieve), any dialog left open (a tag's
edit, Save As, an export) is cancelled first, and once its caller has seen
the cancel, every slot showing a retrieved image is closed, unsaved edits
included, the retrieve folder is deleted, and the results and study details
are cleared. The page says "The PACS session ended after 15 minutes without
activity. Its images were closed and deleted." (", including unsaved
changes." when there were some) with *Search again*, and the status bar says the same until a
file is opened. Local files stay open. The time is set in the PACS servers
dialog, from 1 to 480 minutes, 15 by default (§4.6, until the product owner
says), and kept in the settings as `pacs/session_minutes`.

**Series numbers.** Two series of a study that share a series number get
file prefixes of their own (the number, then a mark from the UID), so the
strip (SRS-065) shows each with its own preview and name; series retrieved
by an earlier open are taken into account.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-066-1 | The status bar and each slot header show the file's source: *Local file*, or *PACS: <server>*; the status bar says *Not for diagnostic use* while a file is open. |
| AC-066-2 | Pixel data shorter than its header describes is never drawn; the image area says the image is incomplete and the tags are shown. |
| AC-066-3 | After the set time without activity, any open dialog is cancelled, then retrieved images are closed and deleted and the results cleared, with a message saying why and whether unsaved changes went; local files stay; a retrieve in progress holds it off. |
| AC-066-4 | The session length is a setting in the servers dialog, 15 minutes by default, 1 to 480. |
| AC-066-5 | Series sharing a series number are kept apart on disk and in the strip. |

## Traceability

- Verified by `tests/test_pacs_safety.py`, `TC-PSAFE-01`, `TC-PSAFE-01b`,
  `TC-PSAFE-02`, `TC-PSAFE-02b`, `TC-PSAFE-03`, `TC-PSAFE-03b`,
  `TC-PSAFE-03c`, `TC-PSAFE-03d`,
  `TC-PSAFE-04`, `TC-PSAFE-05`.
- Implemented by `Document.source`, `_source_of`, `LOCAL_SOURCE` and
  `INTENDED_USE_NOTICE` in `app/file_io.py`; `SlotHeader.source` in
  `app/slot.py`; `source_label` and `notice_label` in `app/window.py`;
  `incomplete_refusal` in `render/limits.py` and its use in
  `prepare_image`; `_ActivityWatch`, `end_pacs_session` and
  `pacs_session_minutes` in `app/pacs.py`; the session field of
  `PacsServersDialog` and `show_session_ended` in `ui/pacs.py`; and
  `series_label(taken)`, `RetrievedStudies.taken` and `source_of` in
  `pacs/retrieve.py`.
