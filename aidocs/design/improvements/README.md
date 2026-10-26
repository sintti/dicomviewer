# Improvement designs

Designs for the items that [IMPROVEMENTS_TRIAGE.md](../../IMPROVEMENTS_TRIAGE.md)
put in the design queue. Each file is the developer's brief for one item: where
it sits in the redesigned window, how it behaves, its states, any new tokens,
and acceptance criteria to start the SRS from. Each has a matching board on the
[design plan canvas](https://claude.ai/artifact/4TyxJc63oKayq2ivDmBUVT), in the
row "Improvements — designs D1 to D8", drawn in the dark theme with numbered
callouts that match the notes beside them.

When a design is finished it moves to the end of the ready queue. New colour
tokens: `error-fg`, `warning-fg` (D1) and `modified-fg` (D7); they are added to
`tokens.json` and the theme by the PR that first uses them.

| # | Item | Design | Status |
|---|---|---|---|
| D1 | 16b Validation panel | [D1-validation-panel.md](D1-validation-panel.md) | Designed; adds the bottom panel shared by D3, D5, D7 |
| D2 | 1b Settings dialog | [D2-settings-dialog.md](D2-settings-dialog.md) | Designed |
| D3 | 20 Raw element inspector | [D3-raw-element-inspector.md](D3-raw-element-inspector.md) | Designed; needs D1 |
| D4 | 17b Pixel probe and window presets | [D4-pixel-probe-and-presets.md](D4-pixel-probe-and-presets.md) | Designed; needs R4 |
| D5 | 9 Tag diff between slots | [D5-tag-diff.md](D5-tag-diff.md) | Designed; needs D1 |
| D6 | 14 Study and series grouping | [D6-study-series-grouping.md](D6-study-series-grouping.md) | Designed |
| D7 | 11 Undo, redo and pending changes | [D7-undo-redo-changes.md](D7-undo-redo-changes.md) | Designed; needs D1 |
| D8 | 18 Sector layouts, ETDRS first | [D8-sector-layouts.md](D8-sector-layouts.md) | Designed; eye orientation decided (mirror for OS) |

## Shared decisions

- **Bottom panel.** Lists and tables wider than a tags panel (findings, bytes,
  tag differences, pending changes) go in one panel under the slot grid, with a
  tab each, toggled by Ctrl+J. It always describes the active slot. Defined in
  D1.
- **New colour tokens** are listed in the design that introduces them and are
  added to `tokens.json` and `ui/theme.py` by that design's PR.
- **Severity and state are never colour alone**: an icon shape and a word go
  with every colour.
