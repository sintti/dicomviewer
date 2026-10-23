"""The window's layout presets (redesign step 23): save the slot layout and
each slot's scan type by name, and apply a preset to a study.

Applied on the viewer, a preset fills the slots from the study of the open
file, read from its folder; on the PACS page, from the selected study's
series, retrieving only those it places. A slot whose scan type the study
lacks is left empty, and the status bar says which.
"""

from PySide6.QtWidgets import QInputDialog, QLineEdit, QMenu, QMessageBox

from dicomviewer.app.background import run_in_background
from dicomviewer.app import settings_store
from dicomviewer.app.file_io import CANCELLED
from dicomviewer.core.presets import (
    EMPTY,
    NAME_LIMIT,
    LayoutPreset,
    dataset_kind,
    match,
    presets_from_json,
    presets_to_json,
    study_series,
)
from dicomviewer.diagnostics import get_logger

log = get_logger(__name__)

#: How long a note on the status bar stays.
NOTE_MS = 10_000


class PresetsMixin:
    """Saving, applying and deleting layout presets."""

    # ── The presets ──────────────────────────────────────────────────────────

    def layout_presets(self) -> list[LayoutPreset]:
        return presets_from_json(self.store.get(settings_store.LAYOUT_PRESETS))

    def _store_presets(self, presets: list[LayoutPreset]):
        self.store.set(settings_store.LAYOUT_PRESETS, presets_to_json(presets))

    def current_layout_preset(self, name: str) -> LayoutPreset:
        """The layout on screen as a preset called *name*."""
        kinds = tuple(dataset_kind(slot.document.dataset) if slot.document.dataset is not None
                      else EMPTY for slot in self.slots[:self.slot_layout])
        return LayoutPreset(name, self.slot_layout, kinds)

    def save_layout_preset(self, name: str | None = None) -> LayoutPreset | None:
        """Keep the layout on screen, and the scan type in each slot, as a
        preset; asked for a name when *name* is None. One of the same name
        is replaced."""
        if not any(slot.document.dataset is not None for slot in self.slots[:self.slot_layout]):
            QMessageBox.information(
                self, "Save Layout as Preset",
                "Open a file in at least one slot first: a preset keeps the scan "
                "type each slot shows.")
            return None
        if name is None:
            suggested = self.current_layout_preset("").describe()
            name, ok = QInputDialog.getText(
                self, "Save Layout as Preset",
                "Name the preset. It keeps the layout and the scan type in each slot:\n"
                + suggested, QLineEdit.EchoMode.Normal, suggested)
            if not ok:
                return None
        name = name.strip()[:NAME_LIMIT]
        if not name:
            return None
        preset = self.current_layout_preset(name)
        presets = self.layout_presets()
        replaced = any(p.name == name for p in presets)
        presets = [p for p in presets if p.name != name] + [preset]
        self._store_presets(presets)
        log.info("Layout preset %s: %d slots", "replaced" if replaced else "saved",
                 preset.count)
        self.status_bar.showMessage(
            f"{'Replaced' if replaced else 'Saved'} the preset “{name}”: {preset.describe()}.",
            NOTE_MS)
        return preset

    def delete_layout_preset(self, name: str) -> bool:
        presets = self.layout_presets()
        kept = [p for p in presets if p.name != name]
        if len(kept) == len(presets):
            return False
        self._store_presets(kept)
        self.status_bar.showMessage(f"Deleted the preset “{name}”.", NOTE_MS)
        return True

    # ── Applying one ─────────────────────────────────────────────────────────

    def apply_layout_preset(self, name: str) -> bool:
        """Fill the slots as preset *name* says, from the selected PACS study
        on the PACS page, or else from the study of the open file."""
        preset = next((p for p in self.layout_presets() if p.name == name), None)
        if preset is None:
            return False
        if self.pacs_shown:
            return self._apply_preset_to_pacs_study(preset)
        return self._apply_preset_to_open_study(preset)

    def _note(self, text: str):
        self.status_bar.showMessage(text, NOTE_MS)

    def _apply_preset_to_open_study(self, preset: LayoutPreset) -> bool:
        ds = self.document.dataset
        if ds is None or not self.current_file:
            self._note("Open a file of the study first: the preset is filled from its study.")
            return False
        study_uid = str(ds.get("StudyInstanceUID", "") or "")
        # The study as the explorer's Studies view grouped it, subfolders
        # and all (D6); else read from the strip's files.
        grouped = self._grouped_study_series(study_uid)
        if grouped is not None:
            series, firsts = grouped
        else:
            files = list(self._folder_files) or [self.current_file]
            try:
                series, firsts = run_in_background(
                    self, "Reading the study's series…",
                    lambda: study_series(files, study_uid))
            except Exception as e:
                log.error("Reading a study's series failed: %s: %s", type(e).__name__, e)
                series, firsts = [], {}
        if not series:                      # the open file at least
            self._note("The study's series could not be read from its folder.")
            return False
        placed = match(preset, series)
        return self._fill_slots(preset, [firsts[s.uid] if s else None for s in placed])

    def _apply_preset_to_pacs_study(self, preset: LayoutPreset) -> bool:
        page = self.pacs_page
        study = page.selected
        if study is None:
            self._note("Select a study first: the preset is filled from its series.")
            return False
        if not page.series or page._series_for != study.uid:
            self._note("The study's series are still being listed. Try again in a moment.")
            return False
        placed = match(preset, page.series)
        wanted = [s for s in placed if s is not None]
        if not wanted:
            self._note(f"This study has no {' or '.join(k for k in preset.kinds if k)} "
                       "series: nothing was opened.")
            return False
        files = self._retrieve_for_opening([(study, wanted)])
        if files is None:
            return False
        return self._fill_slots(preset, [files[0][s.uid][0] if s else None for s in placed])

    def _fill_slots(self, preset: LayoutPreset, paths: list[str | None]) -> bool:
        """Show *paths* in the preset's slots, A first; close a slot with no
        path, so nothing of another study is left beside this one."""
        self.set_pacs_shown(False)
        self.set_slot_layout(preset.count, remember=False)
        targets = self.slots[:preset.count]
        stopped = None                  # the slot whose unsaved edits were kept
        for slot, path in zip(targets, paths):
            self.activate_slot(slot)
            if path is None:
                if slot.document.path:
                    if not self._confirm_discard_if_modified():
                        stopped = slot  # kept unsaved edits: the rest stay too
                        break
                    if slot.document.path:
                        self._close_file()
            elif self.load_file(path) == CANCELLED:
                stopped = slot
                break
        self.activate_slot(targets[0])
        self._focus_open_file()             # the ring and focus on A's file
        missing = [(slot.letter, kind) for slot, kind, path
                   in zip(targets, preset.kinds, paths) if kind and path is None]
        if stopped is not None:
            self._note(f"Applied the preset “{preset.name}” only in part: slot "
                       f"{stopped.letter} kept its unsaved changes, and it and the "
                       "slots after it were left as they were.")
        elif missing:
            self._note("No " + ", ".join(f"{kind} series for slot {letter}"
                                         for letter, kind in missing)
                       + " in this study: left empty.")
        else:
            self._note(f"Applied the preset “{preset.name}”.")
        return True

    # ── Menus ────────────────────────────────────────────────────────────────

    def _fill_apply_menu(self, menu: QMenu):
        """List the presets in *menu*, each applying itself."""
        menu.clear()
        presets = self.layout_presets()
        if not presets:
            none = menu.addAction("No presets yet: arrange the slots, then Save Layout as Preset")
            none.setEnabled(False)
        for preset in presets:
            action = menu.addAction(f"{preset.name}  —  {preset.describe()}")
            action.triggered.connect(
                lambda _checked=False, name=preset.name: self.apply_layout_preset(name))

    def _fill_delete_menu(self, menu: QMenu):
        menu.clear()
        presets = self.layout_presets()
        menu.setEnabled(bool(presets))
        for preset in presets:
            action = menu.addAction(preset.name)
            action.triggered.connect(
                lambda _checked=False, name=preset.name: self.delete_layout_preset(name))

    def _fill_presets_menu(self, menu: QMenu):
        """The title bar's menu: apply, then save and delete."""
        self._fill_apply_menu(menu)
        menu.addSeparator()
        menu.addAction(self.save_preset_action)
        delete = menu.addMenu("Delete Preset")
        self._fill_delete_menu(delete)
