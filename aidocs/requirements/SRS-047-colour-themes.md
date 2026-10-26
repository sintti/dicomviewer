# SRS-047 — Draw the application in a dark or a light theme

| Field | Value |
|---|---|
| **ID** | SRS-047 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/theme.py`, `dicomviewer/ui/icons.py`, `dicomviewer/app/window.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/ui/header_strip.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/sectors/panel.py`, `dicomviewer/ui/tag_edit_dialog.py` |
| **Status** | Implemented |

## Requirement

The system shall draw the whole application in one of two colour themes, Dark
and Light, taken by name from the design system's colour tokens;
shall let the user switch between them at any time and remember the choice; and
shall draw the pixel data on a black surface in either theme.

## Rationale

Step 1 of the UI redesign plan ("Theme tokens and switch"). The same reader
works in a bright office and in a dim reading room, and an application that is
comfortable in one is tiring in the other.

**Tokens by name.** The colours are the design system's tokens, held in the code
under the same names (`chrome-bg`, `fg-muted`, `accent` …), so that a value
checked against the design is found by the name the design gives it, and a
later step that builds a region the design names already has its colours.

**One application-wide style, not per-widget colours.** A theme is a palette
and one style sheet applied to the application. Widgets take part by object
name and never set a colour of their own, so a switch reaches every widget in
one step and none is left in the theme before.

**Fusion on every platform.** The native macOS and Windows styles ignore much of
the palette, so the two themes would look like neither the design nor each
other there. Fusion draws from the palette everywhere.

**The pixel area stays black.** Grey levels are judged against their
surroundings, and a light surround makes the same image read darker. The image
and the sector wheels, which are a figure drawn in light ink, sit on the
`viewport` token, black in both themes.

**Dark first.** The design system names Dark as the default.

**Deliberately excluded:** following the operating system's light or dark
setting. The design asks for an explicit choice that is remembered, and a
reading room's display is often set apart from the system it runs on. It can be
added later as a third choice.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-047-1 | With no theme remembered, the application starts in Dark. |
| AC-047-2 | *View → Theme* lists Dark and Light as exclusive checkable commands, the one in force checked. Choosing one draws the application in it at once. |
| AC-047-3 | A toolbar button switches to the other theme. It shows a sun while Dark is in force and a moon while Light is, and its text and tooltip name the theme it switches to, so it has an accessible name without showing text. |
| AC-047-4 | The choice is remembered and decides the theme of the next session. A remembered value that names no theme is treated as none remembered. |
| AC-047-5 | Every colour token the style uses has the value the design system gives it, in both themes. |
| AC-047-6 | The image viewport and the sector analysis panel are drawn on the `viewport` token, black, in both themes; text drawn on them uses `overlay-fg`, a neutral grey. |
| AC-047-7 | Rows the tag tree draws dimmed (`Item i` rows, the placeholder, a tree error) take the new theme's dimmed colour when the theme is switched with them on screen, with no file reloaded. |
| AC-047-8 | A theme switch is recorded in the log, naming the theme. |
| AC-047-9 | No widget sets a colour of its own in a style sheet; the application's style sheet is the only one. |

## Traceability

- Verified by `tests/test_theme.py`, `TC-THEME-01` … `TC-THEME-09`, each citing
  the criterion it covers. As with SRS-039 … SRS-046, these IDs live with the
  tests and are not in [`../TEST_CASES.md`](../TEST_CASES.md).
- AC-023-8's grey placeholder now comes from the theme: the label is viewport
  text in `overlay-fg`. TC-IMG-07 checks that rather than a style sheet of the
  label's own.
- AC-012-3's "palette's mid colour" is kept: the theme sets the palette's Mid
  role to the `fg-muted` token, which passes as text in both themes.

## Notes

**Names and colours.** The themes began as approximations of VS Code's Dark
2026 and Quiet Light and carried those names. On 2026-10-26 Erkka had them
renamed to plain Dark and Light, and the light theme's purples (title bar,
status bar, accent, buttons, active rail icon) and its green selection replaced
with neutral greys and a muted steel blue (`#3d6f99`), which fit macOS and the
other systems better. The stored setting keeps the ids `dark` and `light`, so a
remembered choice needs no migration. A changed value needs its contrast
checked again: 4.5:1 for text, 3:1 for control borders and the focus ring.

**Where the toggle lives.** The design puts it in a 36px title bar. Until step
2 (app shell) builds that bar it sits at the far end of the toolbar, which is
where the title bar's right end will be.
