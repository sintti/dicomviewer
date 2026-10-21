"""The recent-files list, persisted through QSettings."""

import os

from PyQt6.QtGui import QAction

from dicomviewer.ui.plain_text import plain_tooltip


class RecentFilesMixin:
    """Reads, updates and renders the recent-files menu."""

    MAX_RECENT = 10

    def _get_recent(self) -> list[str]:
        return self.settings.value("recent_files", [], type=list)

    def _add_to_recent(self, path: str):
        recent = self._get_recent()
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        recent = [p for p in recent if os.path.isfile(p)][:self.MAX_RECENT]
        self.settings.setValue("recent_files", recent)
        self._update_recent_menu()

    def _clear_recent(self):
        self.settings.setValue("recent_files", [])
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
