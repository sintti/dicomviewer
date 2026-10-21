"""Sibling-file navigation within the folder of the open file."""

import os

from dicomviewer.core.paths import _is_browsable, _natural_key
from dicomviewer.diagnostics import get_logger, path_for_log

log = get_logger(__name__)


def list_siblings(path: str) -> list[str]:
    """The browsable files beside *path*, *path* included, in natural order.

    One directory read: ``os.scandir`` reports whether each entry is a file
    from the listing itself on Windows and on most local filesystems, where a
    separate ``isfile`` per sibling cost one round trip each on a network
    share. Touches no widget, so it runs on the worker thread that opens the
    file. Raises OSError when the folder cannot be listed.
    """
    folder = os.path.dirname(path)
    files = []
    with os.scandir(folder) as entries:
        for entry in entries:
            if not _is_browsable(entry.name):
                continue
            try:
                if entry.is_file():
                    files.append(os.path.join(folder, entry.name))
            except OSError:
                continue        # e.g. a link to somewhere unreachable
    if path not in files:
        # The open file has an unusual extension — include it anyway.
        files.append(path)
    files.sort(key=lambda p: _natural_key(os.path.basename(p)))
    return files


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
        try:
            files = list_siblings(path)
        except OSError as e:
            files = e
        self._set_folder_files(path, files)

    def _set_folder_files(self, path: str, files: "list[str] | OSError"):
        """Adopt a listing made by :func:`list_siblings`, or the error it raised."""
        if isinstance(files, OSError):
            folder = os.path.dirname(path)
            log.warning("Folder %s could not be listed, so the open file is "
                        "the only sibling: %s: %s",
                        path_for_log(folder), type(files).__name__, files)
            files = [path]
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
        target = self._folder_files[new_index]
        # Stepping within the folder: the listing already made is reused
        # rather than read again, which on a network share is the slow part.
        self.load_file(target, rescan_folder=False)  # guard runs inside load_file
        if self.current_file != target and not os.path.isfile(target):
            # The sibling has gone since the folder was listed: list it again,
            # so the controls stop offering it.
            self._scan_folder(self.current_file or target)
