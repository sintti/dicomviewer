"""The recent-files list, persisted through QSettings."""

import os

from PySide6.QtGui import QAction

from dicomviewer.app import settings_store
from dicomviewer.ui.plain_text import plain_tooltip


class RecentFilesMixin:
    """Reads, updates and renders the recent-files menu."""

    @property
    def recent_limit(self) -> int:
        """How many recent files are kept (the settings dialog's General)."""
        return self.store.get(settings_store.RECENT_LIMIT)

    def _get_recent(self) -> list[str]:
        """The recent files the menu lists: the kept list, to the limit."""
        return self._kept_recent()[:self.recent_limit]

    def _kept_recent(self) -> list[str]:
        """Every path kept, up to the largest limit the setting allows.

        The limit is applied when the list is read, not by dropping what is
        kept, so lowering it and raising it again gives the files back.
        """
        return self.store.get(settings_store.RECENT_FILES)

    def _add_to_recent(self, path: str):
        recent = self._kept_recent()
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        # Not checked against the disk here: a missing entry is dropped when it
        # is chosen (_forget_recent), so a path on a disconnected share cannot
        # stall every open.
        self.store.set(settings_store.RECENT_FILES,
                       recent[:settings_store.RECENT_LIMIT.maximum])
        self._update_recent_menu()

    def _forget_recent(self, path: str):
        """Drop *path* from the list, once it has turned out to be missing."""
        recent = self._kept_recent()
        if path in recent:
            recent.remove(path)
            self.store.set(settings_store.RECENT_FILES, recent)
            self._update_recent_menu()

    def _clear_recent(self):
        self.store.set(settings_store.RECENT_FILES, [])
        self._update_recent_menu()

    def _update_recent_menu(self):
        self.recent_menu.clear()
        recent = self._get_recent()
        if not recent:
            empty = QAction("(No recent files)", self)
            empty.setEnabled(False)
            self.recent_menu.addAction(empty)
            return
        for path in recent:
            action = QAction(os.path.basename(path), self)
            action.setToolTip(plain_tooltip(path))
            action.setData(path)
            action.triggered.connect(lambda checked, p=path: self.load_file(p))
            self.recent_menu.addAction(action)
