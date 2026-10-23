"""The explorer's Studies view, as the window drives it (D6, SRS-079).

Choosing a series narrows the file strip to its files and opens the first;
choosing a study shows one preview per series; Other files and Not readable
list those files. A series opens in a chosen slot, and a study, or one scan
type of it, opens its series in a grid as the PACS page does. The Folders
view, the chip's × and Open File show the whole folder again.
"""

from __future__ import annotations

from PySide6.QtGui import QAction, QActionGroup

from dicomviewer.app import settings_store as ss
from dicomviewer.app.folder_nav import StripScope
from dicomviewer.core.study_index import SeriesGroup, StudyGroup
from dicomviewer.pacs.query import Series
from dicomviewer.ui.explorer import FOLDERS, STUDIES, VIEWS
from dicomviewer.ui.study_browser import MAX_GRID, OTHERS, UNREADABLE

VIEW_NAMES = {FOLDERS: "&Folders", STUDIES: "&Studies"}


def series_scope(series: SeriesGroup) -> StripScope:
    status = f"Series {series.number}" if series.number is not None else series.caption
    return StripScope(series.caption, series.detail, series.files, status=status)


def study_scope(study: StudyGroup) -> StripScope:
    """One preview per series, each under its series' name."""
    series_of = {path: one.key for one in study.series for path in one.files}
    captions = {one.key: one.caption for one in study.series}
    n, files = len(study.series), len(study.files)
    return StripScope(study.caption,
                      f"{n} series · {files} file{'' if files == 1 else 's'}",
                      study.files, series_of, captions)


class StudiesMixin:
    """Wires the explorer's Studies view to the strip and the slots."""

    def _setup_studies(self):
        studies = self.explorer.studies
        studies.series_chosen.connect(self.choose_study_series)
        studies.study_chosen.connect(self.choose_local_study)
        studies.files_chosen.connect(self.choose_ungrouped_files)
        studies.open_in_slot.connect(self.open_series_in_slot)
        studies.open_grid.connect(self.open_series_grid)
        studies.show_in_folders.connect(self.show_in_folders)
        self.explorer.view_changed.connect(self._on_explorer_view)
        self.file_strip.scope_closed.connect(self.clear_strip_scope)

    def _open_from_folders(self, path: str):
        """A file chosen in Folders: its folder in the strip, not a scope."""
        self.clear_strip_scope()
        self.load_file(path)

    def _setup_explorer_view_menu(self, view_menu):
        """View › Explorer View › Folders / Studies, as the heading has."""
        menu = view_menu.addMenu("E&xplorer View")
        group = QActionGroup(self)
        group.setExclusive(True)
        self.explorer_view_actions: dict[str, QAction] = {}
        for view in VIEWS:
            action = QAction(VIEW_NAMES[view], self)
            action.setCheckable(True)
            action.setChecked(view == FOLDERS)
            action.triggered.connect(lambda _checked=False, v=view: self.set_explorer_view(v))
            group.addAction(action)
            menu.addAction(action)
            self.explorer_view_actions[view] = action

    @property
    def study_grouping(self):
        return self.explorer.studies.grouping

    # ── The view ─────────────────────────────────────────────────────────────

    def set_explorer_view(self, view: str, remember: bool = True):
        """Show Folders or Studies, opening the explorer if it is closed."""
        if not self.explorer_shown:
            self.set_explorer_shown(True)
        self.explorer.set_view(view)
        self._show_explorer_view(view, remember)

    def _on_explorer_view(self, view: str):
        self._show_explorer_view(view, True)

    def _show_explorer_view(self, view: str, remember: bool):
        self.explorer_view_actions[view].setChecked(True)
        self.explorer.studies.set_slot_letters(
            [slot.letter for slot in self.slots[:self.slot_layout]])
        if view == FOLDERS:
            self.clear_strip_scope()
        if remember:
            self.store.set(ss.EXPLORER_VIEW, view)

    def _restore_explorer_view(self):
        self.explorer.set_view(self.store.get(ss.EXPLORER_VIEW))
        self.explorer_view_actions[self.explorer.view].setChecked(True)

    # ── Choosing rows ────────────────────────────────────────────────────────

    def choose_study_series(self, key: str) -> bool:
        """Narrow the strip to a series and open its first file in the active
        slot, unless that slot already shows one of its files."""
        series = self.study_grouping.find(key)
        if not isinstance(series, SeriesGroup):
            return False
        self._set_strip_scope(series_scope(series))
        self._show_scope(self.current_file)
        if self.current_file not in series.files:
            self.load_file(series.files[0])
        return True

    def choose_local_study(self, key: str) -> bool:
        """Show one preview per series of the study in the strip."""
        study = self.study_grouping.find(key)
        if not isinstance(study, StudyGroup):
            return False
        self._set_strip_scope(study_scope(study))
        self._show_scope(self.current_file)
        return True

    def choose_ungrouped_files(self, key: str) -> bool:
        """Other files or Not readable: those files in the strip."""
        grouping = self.study_grouping
        files = grouping.others if key == OTHERS else grouping.unreadable \
            if key == UNREADABLE else ()
        if not files:
            return False
        title = "Other files" if key == OTHERS else "Not readable"
        self._set_strip_scope(StripScope(
            title, f"{len(files)} file{'' if len(files) == 1 else 's'}", files))
        self._show_scope(self.current_file)
        return True

    # ── Opening into slots ───────────────────────────────────────────────────

    def open_series_in_slot(self, key: str, letter: str) -> bool:
        """Open a series in slot *letter*, its files in the strip."""
        series = self.study_grouping.find(key)
        slot = next((s for s in self.slots[:self.slot_layout] if s.letter == letter), None)
        if not isinstance(series, SeriesGroup) or slot is None:
            return False
        self.activate_slot(slot)
        return self.choose_study_series(key)

    def open_series_grid(self, key: str) -> bool:
        """Open a study's or scan type's series (up to four) in a grid, as
        the PACS page does: one slot for each, the study in the strip."""
        series = self.explorer.studies.grid_series(key)[:MAX_GRID]
        if not series:
            return False
        study = self.study_grouping.study_of(series[0])
        if study is not None:
            self._set_strip_scope(study_scope(study))
        return self._open_in_slots([one.files[0] for one in series], recent=True)

    def show_in_folders(self, path: str):
        """Switch to Folders with *path* selected."""
        self.set_explorer_view(FOLDERS)
        self.explorer.reveal(path)

    # ── Layout presets on a local study (SRS-067) ────────────────────────────

    def _grouped_study_series(self, study_uid: str):
        """The series of study *study_uid* as Studies grouped it, and each
        one's first file; None if Studies has not grouped it."""
        study = self.study_grouping.study_with_uid(study_uid) if study_uid else None
        if study is None:
            return None
        series = [Series(one.uid or one.key, one.number, one.modality, one.description,
                         len(one.files)) for one in study.series]
        firsts = {s.uid: one.files[0] for s, one in zip(series, study.series)}
        # The slots it fills stay in the strip's scope: the whole study.
        self._set_strip_scope(study_scope(study))
        return series, firsts
