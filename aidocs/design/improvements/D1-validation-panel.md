# D1 — Validation panel, and the bottom panel

Feature 16b: the screen half of [SRS-046](../../requirements/SRS-046-validate-the-open-file.md).
The rules themselves are R2 (16a) and are not redesigned here.

Canvas board: **D1 · Validation panel (16b)** on the
[design plan](https://claude.ai/artifact/4TyxJc63oKayq2ivDmBUVT).

## Why it moved

SRS-046 put findings in "a third tab after Image and Sector Analysis". The
redesign made every slot its own small viewer, and a findings table is wider
than a slot in the four-slot layout. Findings also have to sit beside the tags
panel they jump into, not replace the image. So the findings go to a new
**bottom panel**, which three later designs share: D3 (Bytes), D5
(Differences) and D7 (Changes).

## The bottom panel (new shell region 9)

| Aspect | Design |
|---|---|
| Place | Under the slot grid and above the status bar, as wide as the slot grid. The explorer, activity rail and tool rail keep their full height. |
| Default | Hidden on first run. Its open state, height and current tab are remembered (layout presets of SRS-067 do not include it). |
| Open and close | A fourth panel toggle in the title bar, after the tags toggle (icon: a box with its lower part ruled off). View › Panel, shortcut **Ctrl+J** (Cmd+J). The status bar counts open it on Problems. A close button in its tab bar. |
| Tab bar | 35px, `chrome-bg`. Tabs in `ui-label` style (capitals): **Problems**, **Bytes**, **Differences**, **Changes**, each added by its own design. The current tab has a 2px `accent` underline and `fg-strong` text. A count badge follows a tab name when it has something to count. |
| Right of the tabs | What the panel is describing, in `fg-muted`: "Slot A · rnfl_od.dcm". Then tab-specific controls, then Maximise (panel takes the slot grid's height, slots keep their headers) and Close. |
| Scope | Always the **active slot**. Activating another slot changes the content; nothing is pinned. |
| Size | Default 260px high; minimum 120px; at most 70% of the window height. Dragged by its top edge. |
| Focus | Ctrl+J moves focus into the panel when it opens, and back to the slot when it closes. Esc in the panel returns focus to the active slot without closing it. |

## Problems tab

**Counts and signal.**

- The status bar gains a clickable item on the right, before "Not for
  diagnostic use": the error icon and count, then the warning icon and count.
  It shows 0 and 0 once a file is open, and nothing without a file. Tooltip:
  "2 errors, 5 warnings. Show problems". Clicking it toggles the panel on
  Problems.
- The slot header shows the same pair, only when there is at least one
  finding, between the file description and the source. Clicking it activates
  that slot and opens the panel on Problems. With one slot it is still shown.
- The Problems tab name carries the total count.
- **Loading a file never opens the panel, never changes its tab and never
  moves focus.** The counts are the whole signal (SRS-046's rule, kept).

**Table.** Columns Severity (icon and the word Error or Warning), Rule (mono),
Location (mono), Message. Rows 26px. Errors first, then warnings, each group in
document order. Location is `File` for file-level findings, the tag for a
top-level element, and a path for an element inside a sequence:
`(3F93,101F)[0] › (3F93,1020)`, items numbered from 0 as in the tags panel.
Message may quote the value, cut as the tags panel cuts values (SRS-011), with
the whole message in the tooltip.

**Filters.** Two toggle buttons right of the tabs, "Errors 2" and
"Warnings 5", both on by default. Off hides that severity. They are remembered.

**Footer.** One line under the table, always present:
"22 rules checked. Required elements for <SOP class name> are not checked."
When checks failed: "22 rules checked. 2 checks could not be completed; Help ›
Recent Problems has the details. Required elements are not checked."

**Empty state.** In place of the table: "No findings from the 22 rules that
were run. Required elements for <SOP class name> are not checked, so this does
not show that the file conforms." Never "No problems" or a tick icon.

**Jump to the tag.** Double-click, or Enter on the current row:

1. Selects the element's row in the active slot's tags panel and scrolls it
   into view, expanding sequence parents.
2. If the tags panel is a rail or hidden, it opens first.
3. If the filter hides the row, the filter is cleared and a one-line notice
   appears under the filter field: "Filter “laterality” cleared to show this
   tag. Restore". Restore puts the filter back. The notice goes when the filter
   is edited or the file changes.
4. Findings at `File`, and findings about an element that is missing, do not
   jump: the row has no action and its tooltip says why.

Focus stays in the Problems table after a jump, so you can walk the findings
with the arrow keys and Enter.

**Marks in the tags panel.** A row whose element has a finding shows the error
or warning icon before its name (the more severe one if there are several);
the tooltip gives rule and message for each. The row keeps its normal colours.

**Editing.** In an editing session the table, counts and marks refresh after
every edit (AC-046-15). The current row is kept if its finding still exists.

## New tokens

| Token | Dark 2026 | Quiet Light | Use |
|---|---|---|---|
| `error-fg` | `#f48771` | `#a31515` | Error icon, and its count. At least 4.5:1 on `chrome-bg` and `editor-bg`. |
| `warning-fg` | `#cca700` | `#7a5800` | Warning icon, and its count. |

Severity is always told by icon shape and word too, never by colour alone.
Count numbers next to the icons use `fg-strong` / `status-fg`.

## Acceptance criteria to use instead of AC-046-10 to 14

| # | Criterion |
|---|---|
| AC-046-10 | The status bar shows the open file's error and warning counts with their icons, 0 included; the slot header shows them when there is at least one finding; the Problems tab label carries the total. Tooltips give errors and warnings separately. |
| AC-046-11 | Loading a file never opens the bottom panel, never changes its current tab, and never moves focus. SRS-033's automatic tab choice is unchanged. |
| AC-046-12 | Problems lists errors first, then warnings, each group in document order, with columns for severity (icon and word), rule, location and message. A message may quote the offending value, truncated as the tags panel truncates values. |
| AC-046-13 | With no findings, Problems says so, naming the number of rules run and that the SOP class's required elements were not checked. It never states or implies conformance. A footer with the same facts is shown under a non-empty list. |
| AC-046-14 | Activating a finding with an element location selects that element in the active slot's tags panel, scrolling it into view, expanding its ancestors, and opening the panel if it is a rail or hidden. If the filter hides the row, the filter is cleared and a notice with Restore says so. A finding with no element location offers no jump. |

Plus, for the panel itself:

| # | Criterion |
|---|---|
| AC-P-1 | The bottom panel starts hidden; Ctrl+J, View › Panel and the title bar toggle show and hide it; its open state, height and tab are restored on the next start. |
| AC-P-2 | The panel describes the active slot and follows activation. |

## Not in this design

- Validation of several files, or marks on file strip previews (SRS-046 keeps
  validation to the open file; it would mean reading every file in a folder).
- Fixing a finding from the panel. Editing stays in the tags panel.
