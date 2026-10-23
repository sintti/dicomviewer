# SRS-075 — Show the settings in one window

| Field | Value |
|---|---|
| **ID** | SRS-075 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/settings_dialog.py`, `dicomviewer/app/settings.py`, `dicomviewer/app/settings_store.py`, `dicomviewer/app/recent.py`, `dicomviewer/app/session.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/diagnostics.py`, `dicomviewer/app/main.py` |
| **Status** | Implemented |

## Requirement

The system shall offer a Settings window that groups the user's settings by
category, finds them by searching, applies each change at once, shows which
settings differ from their defaults and puts them back, and shows a setting
that an environment variable decides for the session as locked.

## Rationale

Improvements backlog R8, feature idea 1b, design D2
([`../design/improvements/D2-settings-dialog.md`](../design/improvements/D2-settings-dialog.md)).
SRS-072 put every setting in one typed store; this is the window onto it.
Before it, the settings that had a place were scattered through menus, and
the rest were environment variables a user had to know about.

**The window.** Not modal, 860 × 600 at first and no smaller than 700 × 440, titled "Settings"; one at a
time, so asking again raises it. Opened by File › Settings… (Ctrl+, or
Cmd+, on macOS, where the item moves to the application menu as
Preferences) and the gear at the foot of the activity rail. Search across
the top, focused on each opening; categories at the left, 200px wide; the
category's page at the right; Restore *Category* defaults and Close in the
footer. Esc closes it.

**The categories.**

| Category | Settings |
|---|---|
| General | Recent files to keep (0 to 20, 10 by default); Clear recent files; Restore window and slot layout on start (on) |
| Appearance | Theme; Tool rail side |
| Viewing | Initial window (from the file, or the full pixel range); Image size on open (fit to slot, or actual size); Pixel probe and Window presets…, added by SRS-077; Tag comparison ignore list…, added by SRS-078 |
| Editing | Allow editing (File › Enable Editing), locked by `DICOMVIEWER_EDITING` |
| PACS | Session timeout; Manage servers… |
| Diagnostics | Log detail (normal or detailed), locked by `DICOMVIEWER_LOG_LEVEL`; Include file paths in the log, locked by `DICOMVIEWER_LOG_PATHS`; Open log folder |

**Applied at once.** There is no OK or Apply. The theme, the rail side and
editing go through the same methods as their menus, so every way of changing
them does the same; a change made from a menu shows in the open window.
Viewing applies to images opened from then on, which its page says beside
its title; what is on screen keeps its view.

**Changed and locked.** A row whose value is not its default carries an
accent bar at its left, says "Changed from the default." with the default in
words, and offers Reset. A row an environment variable decides has its
control disabled, a lock, and "Set by *VARIABLE* for this session. Your
choice applies when it is not set."; its stored choice is kept, and neither
Reset nor Restore defaults touch it.

**Deliberately excluded:** the pixel probe and window presets (D4, which add
their rows to Viewing: SRS-077); per-machine scope, exported settings files and
administrator locks, feature idea 1's open decisions.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-075-1 | File › Settings… (Ctrl+,, the Preferences role) and the activity rail's gear open a non-modal window titled Settings, 860 × 600, with its search focused; asking again shows the same window; Esc closes it. |
| AC-075-2 | It lists General, Appearance, Viewing, Editing, PACS and Diagnostics, each with "N changed" when N of its settings differ from their defaults, and the footer's Restore names the category shown. |
| AC-075-3 | Search matches a setting's label or description and hides the categories and rows without a match; with no match it says "No settings match “…”."; cleared, the category chosen before the search is shown again. |
| AC-075-4 | Each change applies at once and is stored: the theme and rail side as their menus do, editing as File › Enable Editing, the recent-files limit capping File › Open Recent without dropping the files kept beyond it, so raising it again lists them, the PACS timeout restarting a running session's timer; a change made elsewhere shows in the open window. |
| AC-075-5 | A changed row shows the accent bar, the default in words and Reset; Reset puts that setting back, and Restore *Category* defaults every setting in the category shown. |
| AC-075-6 | A row an environment variable decides is disabled and shows the lock and the variable's name; its stored choice is kept and is not reset. |
| AC-075-7 | The initial window and the image size on open apply to every image opened afterwards, in every slot including ones added later, and not to the images on screen. |
| AC-075-8 | Log detail and file paths in the log apply at once and from the next start, unless their environment variables are set, which decide. |
| AC-075-9 | With Restore window and slot layout off, the next window opens at the design's size and the one-slot layout; the kept layout is used again once it is back on. |
| AC-075-10 | In either theme its check boxes, radio buttons and spin boxes show their edges, checked or not, enabled or locked; at its smallest size each row is as tall as its wrapped words, also after a change adds to them, and nothing scrolls across. |

## Traceability

- Verified by `tests/test_settings_dialog.py`, `TC-SETD-01` … `TC-SETD-12`
  (with 07b and 09b), each citing the criterion it covers. As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- The window: `dicomviewer.ui.settings_dialog.SettingsDialog`, its rows
  `SettingRow`, described by `Row` and `Category`. What the rows are and what
  each change does: `dicomviewer.app.settings.SettingsMixin`
  (`_settings_categories`, `_on_setting_changed`).
- The settings: `RECENT_LIMIT`, `RESTORE_SESSION`, `INITIAL_WINDOW`,
  `OPEN_SIZE`, `LOG_DETAIL`, `LOG_PATHS` in
  `dicomviewer.app.settings_store`, beside the ones SRS-072 already had.
- Logging: `diagnostics.set_log_preferences` and `environment_decides`, and
  `app.main.main`, which reads the two at start before the window exists.

## Notes

Amends SRS-005 (the limit is a setting, 10 by default, applied to what the
menu lists rather than to what is kept: up to 20 paths are kept, so lowering
the limit by a stray scroll loses nothing), SRS-027 and SRS-028
(an image may open at the full pixel range, or at actual size), SRS-036 (the
layout is restored only while Restore window and slot layout is on) and
SRS-042 (log detail and paths are settings, which the variables override).

**Readings of the design.** The design's "Restore window and slot layout"
covers the window's size and place, each slot's image | tags split and the
slot layout; the bottom panel keeps its own state (SRS-074). Restore
defaults leaves the buttons' actions alone: they are not settings. The
smallest size is not in the design; 700 × 440 keeps the categories at their
200px and a row's words, control and Reset side by side.

Amended by [SRS-077](SRS-077-pixel-probe-and-window-presets.md): Viewing
gains Pixel probe, which applies at once, and Window presets…, which opens
the table of the user's window presets.

Amended by [SRS-078](SRS-078-tag-differences.md): Viewing gains Tag
comparison ignore list…, the Differences tab's ignore list.
