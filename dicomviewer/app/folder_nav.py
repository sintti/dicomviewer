"""Sibling-file navigation within the folder of the open file."""

import os

from dicomviewer.core.paths import _is_browsable, _natural_key
from dicomviewer.diagnostics import get_logger, path_for_log

log = get_logger(__name__)


class FolderNavMixin:
    """The ◀ ▶ navigation over the browsable siblings of the open file."""

    # Kept as thin delegators to the module-level free functions so existing
    # call sites and tests that target either form keep working. (DICOM_EXTS
    # itself now lives only at module scope, next to _is_browsable/_natural_key.)
    _natural_key = staticmethod(_natural_key)

    def _is_browsable(self, name: str) -> bool:
        return _is_browsable(name)

    def _scan_folder(self, path: str):
        """Build the sorted list of sibling DICOM files and locate `path` in it."""
        folder = os.path.dirname(path)
        try:
            names = os.listdir(folder)
        except OSError as e:
            log.warning("Folder %s could not be listed, so the open file is "
                        "the only sibling: %s: %s",
                        path_for_log(folder), type(e).__name__, e)
            self._folder_files = [path]
            self._folder_index = 0
            self._update_nav_state()
            return

        files = [
            os.path.join(folder, n) for n in names
            if self._is_browsable(n) and os.path.isfile(os.path.join(folder, n))
        ]
        if path not in files:
            # The open file has an unusual extension — include it anyway.
            files.append(path)
        files.sort(key=lambda p: self._natural_key(os.path.basename(p)))

        self._folder_files = files
        try:
            self._folder_index = files.index(path)
        except ValueError:
            self._folder_index = -1
        self._update_nav_state()

    def _update_nav_state(self):
        n = len(self._folder_files)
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
        if not (0 <= new_index < len(self._folder_files)):
            return
        self.load_file(self._folder_files[new_index])   # guard runs inside load_file
