"""Sibling-file navigation within the folder of the open file."""

import os
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
)

from dicomviewer.core.paths import is_browsable, natural_key
from dicomviewer.diagnostics import get_logger, path_for_log

log = get_logger(__name__)


#: Widgets in which Left and Right move a text cursor. While one has focus the
#: arrow keys are its own, and never switch files (step 5).
TEXT_INPUTS = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox)


def typing_has_focus() -> bool:
    """Whether keyboard focus is in a widget the user types into."""
    return isinstance(QApplication.focusWidget(), TEXT_INPUTS)


class FolderNavMixin:
    """The ◀ ▶ navigation over the browsable siblings of the open file."""

    #: A folder listing is reused for this long even if the folder's modified
    #: time looks unchanged, which on a network share or FAT volume it can for
    #: a second or two after a file is added.
    FOLDER_SCAN_MAX_AGE_S = 10.0

    def _scan_folder(self, path: str):
        """Build the sorted list of sibling DICOM files and locate `path` in it.

        Browsing a large folder on a network share used to list and stat every
        entry on every ◀ ▶. The listing is now kept while the folder's
        modified time is unchanged (and for at most FOLDER_SCAN_MAX_AGE_S), so
        stepping through it only moves the index.
        """
        folder = os.path.dirname(path)
        try:
            stamp = os.stat(folder).st_mtime_ns
        except OSError:
            stamp = None
        scan = self._folder_scan
        if (stamp is not None and scan is not None and scan[:2] == (folder, stamp)
                and time.monotonic() - scan[2] < self.FOLDER_SCAN_MAX_AGE_S
                and path in self._folder_files):
            self._folder_index = self._folder_files.index(path)
            self._update_nav_state()
            return

        try:
            # scandir reports each entry's type with the listing, so this is
            # one directory read rather than a stat per file.
            with os.scandir(folder) as entries:
                files = [entry.path for entry in entries
                         if is_browsable(entry.name) and entry.is_file()]
        except OSError as e:
            log.warning("Folder %s could not be listed, so the open file is "
                        "the only sibling: %s: %s",
                        path_for_log(folder), type(e).__name__, e)
            self._folder_scan = None
            self._folder_files = [path]
            self._folder_index = 0
            self._update_nav_state()
            return

        if path not in files:
            # The open file has an unusual extension — include it anyway.
            files.append(path)
        files.sort(key=lambda p: natural_key(os.path.basename(p)))

        self._folder_scan = (folder, stamp, time.monotonic()) if stamp is not None else None
        self._folder_files = files
        try:
            self._folder_index = files.index(path)
        except ValueError:
            self._folder_index = -1
        self._update_nav_state()

    def _strip_entries(self) -> tuple[list[str], int, list[str] | None]:
        """What the strip shows: a preview for each file in the folder or,
        for a study retrieved from a PACS, one for each series, its first
        image, under the series' name. Left and Right still step a file at a
        time. Each file's series' first file is kept for the slot badges."""
        files, index = self._folder_files, self._folder_index
        store = getattr(self, "pacs_retrieved", None)
        self._strip_first_of = {}
        if not files or store is None or not store.holds(files[0]):
            return files, index, None
        firsts: dict[str, str] = {}
        for path in files:
            first = firsts.setdefault(store.series_key(path), path)
            self._strip_first_of[path] = first
        paths = list(firsts.values())
        captions = [store.series_label_of(path) or os.path.basename(path) for path in paths]
        current = (paths.index(self._strip_first_of[files[index]])
                   if 0 <= index < len(files) else -1)
        return paths, current, captions

    def _update_nav_state(self):
        n = len(self._folder_files)
        self.file_strip.set_files(*self._strip_entries())
        self._show_slot_letters()
        self._show_in_explorer()
        self.prev_action.setEnabled(self._folder_index > 0)
        self.next_action.setEnabled(0 <= self._folder_index < n - 1)
        if n and self._folder_index >= 0:
            self.nav_label.setText(f"{self._folder_index + 1} / {n}")
        else:
            self.nav_label.setText("")

    def _navigate(self, delta: int):
        if not self._folder_files:
            return
        new_index = self._folder_index + delta
        # A file that cannot be opened is reported and stepped past, in the
        # same direction; stopping on it left ◀ ▶ unable to get beyond it.
        while 0 <= new_index < len(self._folder_files):
            outcome = self.load_file(self._folder_files[new_index])  # guard inside
            if outcome != "failed":
                return
            new_index += delta

    def keyPressEvent(self, event):
        """Left and Right switch files, from wherever they were not used.

        Reaching the window means the focused widget passed the key on: a text
        field, a slider or the tag tree each keep Left and Right for
        themselves, and those never get here. The first and last file stop.
        """
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step is None or modifiers != Qt.KeyboardModifier.NoModifier:
            super().keyPressEvent(event)
            return
        event.accept()
        if typing_has_focus():
            return
        self._navigate(step)

    def _focus_open_file(self):
        """Put focus on the open file's preview, so Left and Right work at once.

        Not while the user is typing: a filter being written keeps its cursor.
        """
        if not typing_has_focus():
            self.file_strip.focus_current()
