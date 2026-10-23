# SRS-072 — Keep the settings in one typed store

| Field | Value |
|---|---|
| **ID** | SRS-072 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/settings_store.py`, and its callers in `dicomviewer/app/` |
| **Status** | Implemented |

## Requirement

The system shall keep every setting it stores in one catalogue, each with
its key, type, default and the values it takes; shall read and write them
through one store that returns each value in its type and the default for a
value absent or not one the setting takes; shall announce each change; and
shall migrate the settings of an earlier version, once, without losing a
stored choice.

## Rationale

Feature idea 1's first half (improvements backlog R5, *1a*). The settings
grew one feature at a time: eighteen keys across the application, each call
site choosing its own default and its own way of checking what came back. The
same mistake was guarded a different way at each (a layout read with `int()`
and a membership test, a tool rail side with `type=str` and a membership
test, a PACS timeout with `int()` and a clamp, a tags panel width with a
`try`). The settings dialog (D2) needs one place that knows, for every setting, what it
is, what it may be and what it was by default.

**The catalogue.** Every key is a `Setting` in `CATALOGUE`: key, kind (bool,
int, str, list or bytes), default, the choices it takes or the range it is
clamped to, whether it is kept per slot, and a label. A new setting is added
there, not as a string at its call site. Keys a module below the
application layer already names (the theme in `ui.theme`, the tags panel's
in `ui.tags_panel`, the presets in `core.presets`, the PACS servers in
`pacs.servers`) are taken from that module, so each key is spelled once.

**The keys stay.** The keys are the ones each feature has always written,
so no user's choices are lost by this change, and slot A keeps the plain key
it had before there were slots (SRS-055). The updater's `update/*` keys
(SRS-044, *Specified*) do not exist yet; the prefix is reserved for them.

**Typed reads.** An INI file stores everything as text, the Windows
registry mostly so, and a macOS property list keeps real booleans and
numbers. So a stored `false` is the string `"false"` on one machine and a
boolean on another, and an INI file gives a one-entry list back as a bare
string. The store turns each back into its setting's type. A value that is
not one the setting takes reads as absent: a layout of `"lots"` or a tool
rail side of `"middle"` opens with the default, as if never stored, and is
logged at debug level. A number outside its range is brought into it (a
PACS timeout of 9,999 minutes is the 480 maximum), as the dialog that sets
it would have.

**Absent is not the default.** `stored()` returns `None` for a setting never
stored, and `get()` its default. The editing gate (SRS-043) depends on the
difference: a mode restored from the settings says so, and one never chosen
says it is the default.

**Writes are checked.** `set()` refuses, with `ValueError`, a value its
setting does not take: that is a mistake in the caller, caught by the tests,
not something to write into the user's settings. Each change is announced
by `changed(key, value)`, once, and not when the value is the one already
stored; `reset()` forgets a value and announces the default.

**Migration.** The catalogue's layout has a version, kept under
`settings/version`; this build writes 1. Settings without one are from before
the store, version 0. The step from 0 to 1 keeps every key and value and
drops one key nothing reads: `splitter_state`, the image | tags split from
before redesign step 7, when the tags sat on the left (SRS-036, SRS-052).
Migration runs each time a store is opened, so it is done once and then
does nothing. Settings from a newer build are left as they are: this build
reads what it knows and does not take the version back.

**Per user.** Settings are kept in `QSettings`' user scope, the user's own
preferences file, registry hive or INI file, as they always were. Per-machine
scope, exported settings files and administrator locks are feature idea 1's
open decisions and are not part of this.

**Deliberately excluded:** the settings dialog (D2, feature 1b);
`ServerStore` (`pacs.servers`), which is below the application layer and
keeps reading its two keys itself, by the names the catalogue uses; and the
environment variables (`DICOMVIEWER_EDITING`, `DICOMVIEWER_LOG_LEVEL`,
`DICOMVIEWER_LOG_PATHS`), which stay where they are read, before any window
exists.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-072-1 | `CATALOGUE` holds one `Setting` per key the application stores, each with a label, and each default one its setting takes. The keys are those the application already used. |
| AC-072-2 | A value written through the store reads back in its setting's type from an INI file: a bool as a bool, a number as an int, a one-entry list as a list, bytes as the same bytes. |
| AC-072-3 | A stored value of the wrong type, or not one of its setting's choices, reads as absent (`stored()` is `None`) and so as the default (`get()`). A number outside its range is clamped into it. A setting never stored is `None` from `stored()`. |
| AC-072-4 | `set()` refuses a value its setting does not take with `ValueError` and writes nothing; it announces `changed(key, value)` once when the value changes and not otherwise. `reset()` removes the key and announces the default. |
| AC-072-5 | A per-slot setting is kept for slot A under its plain key and for each other slot under the key with `_` and the slot's letter; it is read and written only through `for_slot()`. |
| AC-072-6 | Opening a store on settings without a version keeps every key and value but `splitter_state`, and writes version 1; opening it again changes nothing. Settings with a version newer than 1 are not changed. |
| AC-072-7 | The window reads and writes every setting through the store: a window opened on an earlier version's settings shows the theme, layout, tool rail and recent files they hold. |

## Traceability

- Verified by `tests/test_settings_store.py`, `TC-SET-01` … `TC-SET-09`, each
  citing the criterion it covers, and by the existing tests of each setting's
  feature, which read and write the same keys. As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- The store: `dicomviewer.app.settings_store` (`Setting`, `CATALOGUE`,
  `SettingsStore`, `migrate`, `MIGRATIONS`). The window's is
  `DicomViewerApp.store`, over the window's `settings`.
- Its callers: `app/window.py` (editing, theme, layout, tool rail, explorer,
  tags panel), `app/session.py` (geometry, splits), `app/recent.py`,
  `app/presets.py`, `app/pacs.py` (session timeout) and `app/main.py` (the
  path-token key).

## Notes

Amends SRS-036: the migration drops the `splitter_state` key it names.
Feature idea 1's dialog is D2, which reads and writes this store: SRS-075,
which adds six settings to the catalogue.
