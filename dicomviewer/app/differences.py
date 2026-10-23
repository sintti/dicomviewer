"""The Differences tab, as the window drives it (D5, SRS-078).

The active slot's file is compared with one other slot's: the first other
slot on screen holding a DICOM file, or the one chosen in the tab's combo,
kept for that pair while both slots keep their files. The comparison runs
again when either file is opened or edited, and only while the panel is
open: a closed panel is compared when it opens.
"""

from __future__ import annotations

import os
import weakref

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFileDialog

from dicomviewer.app import settings_store as ss
from dicomviewer.core.export import same_file, write_bytes_atomically
from dicomviewer.core.tag_diff import (
    IgnoreList, compare, diff_csv, pixel_digest, summarise,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.platform import key_hint
from dicomviewer.ui.diff_view import DiffView, IgnoreListDialog
from dicomviewer.ui.tags_panel import OPEN

log = get_logger(__name__)

DIFFERENCES = ss.DIFFERENCES_TAB
#: How long a note on the status bar stays.
NOTE_MS = 10_000


class DifferencesMixin:
    """Builds and drives the Differences tab."""

    def _setup_differences(self):
        self.diff_view = DiffView()
        self.bottom_panel.add_tab(DIFFERENCES, "Differences", self.diff_view,
                                  self.diff_view.controls)
        self.diff_view.other_chosen.connect(self._on_diff_other_chosen)
        self.diff_view.row_selected.connect(lambda row: self._show_diff_row(row, False))
        self.diff_view.row_activated.connect(lambda row: self._show_diff_row(row, True))
        self.diff_view.ignore_requested.connect(self.edit_diff_ignore)
        self.diff_view.export_requested.connect(self.export_differences_csv)
        self.diff_view.shown_changed.connect(
            lambda n: self.bottom_panel.set_badge(DIFFERENCES, n))
        self.bottom_panel.tab_changed.connect(lambda _key: self._refresh_differences())
        #: For each active slot's letter, the other slot chosen, and the two
        #: files it was chosen for.
        self._diff_choice: dict[str, tuple[str, str, str]] = {}
        #: The last comparison: the pair's key, and its rows.
        self._diff_rows: tuple[tuple, list] | None = None
        self._diff_stale = True
        #: Each dataset's Pixel Data digest, by its id, with a weak reference
        #: to it: a file stepped past is not hashed again for each comparison.
        self._pixel_digests: dict[int, tuple[weakref.ref, tuple[int, str]]] = {}

    def _setup_compare_action(self, view_menu):
        """View › Compare Tags, which opens the panel on Differences."""
        self.compare_action = QAction("&Compare Tags", self)
        self.compare_action.setShortcut(QKeySequence("Ctrl+Shift+D"))
        self.compare_action.setToolTip(
            "Compare the active slot's tags with another slot's" + key_hint("Ctrl+Shift+D"))
        self.compare_action.triggered.connect(self.show_differences)
        view_menu.addAction(self.compare_action)

    def show_differences(self):
        """Open the panel on Differences."""
        self.bottom_panel.set_current(DIFFERENCES)
        self.set_bottom_panel_shown(True)
        self._refresh_differences()

    def diff_ignore(self) -> IgnoreList:
        return IgnoreList.from_json(self.store.get(ss.DIFF_IGNORE))

    # ── The pair ─────────────────────────────────────────────────────────────

    def _diff_candidates(self) -> list:
        """The other slots on screen that hold a DICOM file."""
        return [slot for slot in self.slots[:self.slot_layout]
                if slot is not self.active_slot and slot.document.dataset is not None]

    def diff_pair(self):
        """(the active slot, the slot it is compared with), or None."""
        active = self.active_slot
        others = self._diff_candidates()
        if active.document.dataset is None or not others:
            return None
        chosen = self._diff_choice.get(active.letter)
        if chosen is not None:
            letter, active_path, other_path = chosen
            other = next((s for s in others if s.letter == letter), None)
            if (other is not None and active.document.path == active_path
                    and other.document.path == other_path):
                return active, other
            del self._diff_choice[active.letter]    # a file changed: forgotten
        return active, others[0]

    def choose_diff_other(self, letter: str):
        """Compare the active slot with slot *letter*."""
        other = next((s for s in self._diff_candidates() if s.letter == letter), None)
        if other is None:
            return
        active = self.active_slot
        self._diff_choice[active.letter] = (letter, active.document.path, other.document.path)
        self._refresh_differences()

    def _on_diff_other_chosen(self, letter):
        if letter:
            self.choose_diff_other(letter)

    # ── Keeping it current ───────────────────────────────────────────────────

    def _differences_changed(self, slot=None):
        """A file was opened, edited or closed in *slot*, or the slots changed.

        The digest kept for *slot*'s file goes: an edit may have changed it.
        """
        self._diff_stale = True
        ds = slot.document.dataset if slot is not None else None
        if ds is not None:
            self._pixel_digests.pop(id(ds), None)
        self._refresh_differences()

    def _pixel_digest(self, ds, element) -> tuple[int, str]:
        """*ds*'s Pixel Data digest, kept until its file is edited or goes."""
        kept = self._pixel_digests.get(id(ds))
        if kept is not None and kept[0]() is ds:
            return kept[1]
        # Those of files no longer open go; an id may be a new file's.
        self._pixel_digests = {key: entry for key, entry in self._pixel_digests.items()
                               if entry[0]() is not None}
        digest = pixel_digest(element)
        try:
            self._pixel_digests[id(ds)] = (weakref.ref(ds), digest)
        except TypeError:               # a dataset that cannot be referred to weakly
            pass
        return digest

    def _refresh_differences(self):
        """Compare again if the panel is open; else when it opens."""
        if not hasattr(self, "diff_view") or not self.bottom_panel_shown:
            return
        pair = self.diff_pair()
        others = self._diff_candidates() if self.active_slot.document.dataset is not None else []
        self.diff_view.set_others(
            [(s.letter, os.path.basename(s.document.path)) for s in others],
            pair[1].letter if pair else None)
        if pair is None:
            self._diff_rows = None
            self.diff_view.show_nothing()
            return
        active, other = pair
        key = (active.letter, other.letter, id(active.document.dataset),
               id(other.document.dataset))
        if self._diff_stale or self._diff_rows is None or self._diff_rows[0] != key:
            try:
                rows = compare(active.document.dataset, other.document.dataset,
                               digest=self._pixel_digest)
            except Exception as e:      # noqa: BLE001 - never costs the window
                log.error("Tag comparison failed: %s: %s", type(e).__name__, e)
                self._diff_rows = None
                self.diff_view.show_nothing(
                    "The two files could not be compared; Help › Recent Problems "
                    "has the details.")
                return
            self._diff_rows = (key, rows)
            self._diff_stale = False
        ignore = self.diff_ignore()
        self.diff_view.show_summary(
            summarise(self._diff_rows[1], ignore), ignore,
            f"{active.letter} · {os.path.basename(active.document.path)}",
            f"{other.letter} · {os.path.basename(other.document.path)}")

    def diff_summary(self):
        """The summary on show, or None."""
        return self.diff_view._summary

    # ── A row chosen ─────────────────────────────────────────────────────────

    def _show_diff_row(self, row, open_folded: bool):
        """Select *row*'s element in both slots' tags panels; a side that
        lacks it selects nothing. Folded panels are opened only if
        *open_folded* (Enter or a double-click)."""
        pair = self.diff_pair()
        if row is None or pair is None:
            return
        for slot, value in zip(pair, (row.a, row.b)):
            tree = slot.tag_tree
            item = tree.item_for_path(row.path) if value is not None else None
            if item is None:
                tree.clearSelection()
                continue
            if open_folded and slot.tags_dock.state != OPEN:
                slot.tags_dock.reveal()
            tree.show_row(item)

    # ── The ignore list and the export ───────────────────────────────────────

    def edit_diff_ignore(self) -> bool:
        """The ignore list, with the current pair's counts; kept on OK."""
        summary = self.diff_summary()
        dialog = IgnoreListDialog(self.diff_ignore(),
                                  summary.by_category if summary is not None else None, self)
        if not self._run_dialog(dialog):
            return False
        self.store.set(ss.DIFF_IGNORE, dialog.ignore_list().to_json())
        return True

    def export_differences_csv(self):
        """Write the rows shown, under a line naming both files."""
        pair = self.diff_pair()
        if pair is None:
            return
        active, other = pair

        def stem(slot):
            return os.path.splitext(os.path.basename(slot.document.path))[0]

        default = os.path.join(os.path.dirname(active.document.path),
                               f"{stem(active)}_vs_{stem(other)}_differences.csv")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Differences as CSV", default, "CSV Files (*.csv)")
        if not path:
            return
        if same_file(path, other.document.path) or self._refuse_overwriting_open_file(path):
            return
        data = diff_csv(self.diff_view.shown_rows(),
                        f"{active.letter} · {active.document.path}",
                        f"{other.letter} · {other.document.path}")
        try:
            write_bytes_atomically(path, data)
        except Exception as e:
            self._export_failed("differences", path, e)
            return
        log.info("Exported %d differences", len(self.diff_view.shown_rows()))
        self.status_bar.showMessage(f"Exported {os.path.basename(path)}", NOTE_MS)
