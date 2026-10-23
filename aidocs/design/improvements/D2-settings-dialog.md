# D2 — Settings dialog

Feature 1b, the dialog on top of R5's settings store (feature 1a). Canvas board:
**D2 · Settings dialog (1b)**.

## Shape

One non-modal window, about 860 × 600, resizable, titled "Settings". Only one
exists per application; opening it again raises it.

- **Search** across the top, focused when the window opens. It filters every
  category at once by label and description (case-insensitive substring).
  Categories with no matching setting drop out of the list; with no match at
  all the page reads "No settings match “…”." Clearing the box restores the
  last category.
- **Category list** on the left, 200px, `chrome-bg`, the current category as
  a selected row (`selection` with the 2px `accent` bar, like the explorer).
  Beside a category's name, in `fg-muted`, "1 changed" when any of its
  settings differs from the default.
- **Page** on the right: the category name as a `ui-title`, an optional
  one-line scope note on the same line ("Applies to images you open from now
  on"), then one row per setting.
- **Footer**: "Restore <Category> defaults" (outline button) on the left,
  **Close** (the one filled button) on the right. Esc closes.

**Changes apply at once.** No OK, Cancel or Apply. Every control writes to the
store when it changes, and open windows react, as the theme switch does today.
A setting that cannot apply to what is already on screen says so in its
description or the page's scope note.

**Opened from** the gear at the foot of the activity rail (drawn in the
redesign, not yet built), File › Settings… with Ctrl+, , and on macOS the
application menu's Settings… (Qt's `PreferencesRole`) with Cmd+, .

## A setting row

Label in `fg-strong`, description under it in `fg-muted` (12px), control on
the right in a 220px column. Rows are separated by a `border` line.

- **Changed from default**: a 2px `accent` bar on the row's left edge, the
  description adds "Changed from the default. <Default value>.", and a Reset
  icon button (`aria-label` "Reset <label> to default") appears beside the
  control. The bar is never the only sign.
- **Decided elsewhere**: when an environment variable fixes a setting for the
  session (`DICOMVIEWER_EDITING`, `DICOMVIEWER_LOG_LEVEL`,
  `DICOMVIEWER_LOG_PATHS`), the control is disabled, a lock icon follows it,
  and the description reads "Set by DICOMVIEWER_EDITING for this session. Your
  choice applies when it is not set." The stored choice is kept and still
  editable once the variable is gone. An administrator lock, if one is ever
  added, uses the same row.

Controls: checkbox for on/off, radio buttons for two or three choices, a
combo box for more, a spin box for numbers with the unit after it, and an
outline button for anything that opens another dialog.

## Categories

Only settings that exist, or that a queued design adds, are listed. A
category with no settings yet is not shown.

| Category | Settings |
|---|---|
| General | Recent files to keep (0–20); Clear recent files (button); Restore window and slot layout on start. |
| Appearance | Theme: Dark 2026 or Quiet Light. Tool rail side: left or right. |
| Viewing | Initial window: from the file, or full pixel range. Image size on open: fit to slot, or actual size 1:1 (R4). Pixel probe on/off and Window presets… (both D4). |
| Editing | Allow editing: the same stored choice as File › Enable Editing. |
| PACS | Session timeout in minutes (the setting SRS-066 put in the servers dialog; the same stored value); Manage servers… opens the existing servers dialog. |
| Diagnostics | Log detail: normal or detailed (debug). Include file paths in the log. Open log folder (button). |

The quick toggles in the title bar, View menu and File menu stay; they and the
dialog read and write the same keys.

## Accessibility

The category list is a list with arrow-key navigation; Tab moves from search to
the list to the page to the footer. Every control has a label linked to it.
The Reset and lock icons have accessible names.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | File › Settings…, Ctrl+, (Cmd+, and the app menu on macOS) and the activity rail gear open the dialog; a second request raises the open one. |
| AC-2 | Every control reads from and writes to the R5 store; a change takes effect in every open window without closing the dialog. |
| AC-3 | Search filters settings across categories by label and description, hides categories with no match, and states when nothing matches. |
| AC-4 | A setting different from its default shows the bar, the default in words and a Reset button; Reset and "Restore <Category> defaults" restore defaults. |
| AC-5 | A setting fixed by an environment variable is shown disabled with a lock and the variable's name; the stored choice is not overwritten. |
| AC-6 | The dialog follows the current theme, and works with the keyboard alone. |

## Not in this design

Exporting or importing a settings file, per-machine scope and administrator
locks (FEATURE_IDEAS item 1's open decisions). The "Decided elsewhere" row is
ready for a lock if that is ever decided. Update settings arrive with item 5;
dictionary paths with item 3's later revisions; anonymisation profiles with
item 7.
