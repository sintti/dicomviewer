"""Sibling-file navigation within the folder of the open file."""

import os
import time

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
                         if self._is_browsable(entry.name) and entry.is_file()]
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
        files.sort(key=lambda p: self._natural_key(os.path.basename(p)))

        self._folder_scan = (folder, stamp, time.monotonic()) if stamp is not None else None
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
