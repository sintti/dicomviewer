# SRS-053 — Fold the tags panel to a rail, or hide it

| Field | Value |
|---|---|
| **ID** | SRS-053 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tags_panel.py`, `dicomviewer/app/window.py`, `dicomviewer/app/session.py`, `dicomviewer/ui/icons.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall show the tags panel (SRS-052) in one of three states, open, a
thin rail, or hidden; shall move between them from the panel's fold button,
the rail and a title bar toggle; and shall remember the state between
sessions.

## Rationale

Step 8 of the UI redesign plan ("Collapse sideways"). The image wants the full
width more often than the tags do, but the tags should stay one click away.

**Three states.** *Open* is the panel of SRS-052. *Rail* folds it to a 30px
strip (`size-tags-rail`) at the right edge of the viewer, reading `TAGS` from
top to bottom under a double chevron; clicking it opens the panel again.
*Hidden* shows neither. The fold button in the panel's heading makes the rail.
The title bar toggle, beside the theme toggle and also under View → Tags Panel,
hides the tags or brings them back as they were, open or rail.

**No jump.** The rail sits beside the splitter, not in it, so it never gets a
handle to drag. Folding gives the panel's width to the image at once, and
opening gives it back exactly: the width the panel had is kept and set in one
step rather than after a layout pass.

**Focus.** Folding with focus in the tags puts it on the rail, so Space opens
them again; opening from the rail puts it on the tag tree. Hiding them hands
focus to the open file's preview (SRS-050) rather than to the next widget in
the tab order, which is the filter field and would swallow the arrow keys. The
rail passes Left and Right up, so they still switch files.

**Searching opens.** Find (Ctrl+F) and stepping to a match (▲ ▼, Enter) open a
folded or hidden panel, since a match nobody can see is no use. Typing in the
filter alone does not: the panel stays as the user left it until they ask to
go to a result.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-053-1 | The tags are in one of the states open, rail and hidden; open shows the panel, rail a 30px strip at the viewer's right edge, full height, and hidden neither. |
| AC-053-2 | The panel heading's fold button makes the rail; activating the rail, by click or by Space, opens the panel. |
| AC-053-3 | A checkable toggle, in the title bar and in the View menu, hides the tags, and shows them again in the state they were in before (open or rail); it is checked while they show. |
| AC-053-4 | The state, and the state the toggle brings back, are remembered between sessions; an unknown saved value is ignored. |
| AC-053-5 | Folding or hiding gives the panel's width to the image, and opening gives the panel back the width it had, in the same session or the next. |
| AC-053-6 | Folding with focus in the tags moves it to the rail, opening from the rail moves it to the tree, and hiding moves it to the open file's preview. The rail passes Left and Right to the window. |
| AC-053-7 | Find, and stepping to a match when there is one, open a folded or hidden panel; typing a filter does not. |
| AC-053-8 | The rail and the fold button are drawn in the theme's colours and change with it. |

## Traceability

- Verified by `tests/test_tags_fold.py`, `TC-FOLD-01` … `TC-FOLD-08`. The width
  across sessions (TC-FOLD-08) came with step 9, after review of step 8 found
  it was kept only within a session.
- Implemented by `TagsDock` (the states), `TagsRail`, the fold button of
  `TagsPanel`, and `DicomViewerApp._on_tags_state_changed`,
  `_restore_tags_state`, `_focus_filter`, `_next_match` and `_previous_match`.
- The icons `chevrons-right`, `chevrons-left` and `panel-tags` are the design
  system's, added to `ui/icons.py`.
