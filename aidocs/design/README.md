# UI redesign — design sources

The redesign is planned in two Claude Design artifacts:

- **Design and implementation plan** — https://claude.ai/artifact/4TyxJc63oKayq2ivDmBUVT
  (layout plan, theme tokens, the Viewer, Compare and PACS screens, and the
  24-step plan with its user stories).
- **Design system** — https://claude.ai/artifact/E9w6B8j5Rta3aX81Touj8m
  (tokens, components, icons).

The plan was written for a browser app. This application is a PySide6 desktop
app, and the plan is carried out here in Qt: tokens become the theme in
`dicomviewer/ui/theme.py`, components become widgets, and the stories' browser
details (folder-picker permission, FTP releases, "tried in Chrome and Firefox")
are read as their desktop equivalents.

`tokens.json` is a copy of the design system's tokens as of step 1. The theme
is checked against it (TC-THEME-05), so a change to the design's colours
arrives as a change to this file, and the test says which code values to
follow.

`PACS_ACCESS.md` is step 17's record: what PACS access the viewer is built
against (DICOMweb first, direct from the app, passwords in the operating
system's credential store) and the questions for the product owner that
steps 18 to 22 wait on.

`improvements/` holds the designs for the post-redesign improvements
(IMPROVEMENTS_TRIAGE.md's design queue, D1 to D8): one brief per item, with a
matching board on the design plan canvas.
