"""Window geometry, splitter layout and shutdown, persisted through QSettings."""

from PySide6.QtWidgets import QApplication


class SessionMixin:
    """Restores and saves the session layout, and guards the exit paths."""

    def _restore_geometry(self):
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.resize(1400, 800)

        splitter_state = self.settings.value("splitter_state")
        if splitter_state:
            self._splitter.restoreState(splitter_state)
        else:
            # Initial 40 / 60 split
            total = self.width()
            self._splitter.setSizes([int(total * 0.4), int(total * 0.6)])

    def _save_session_layout(self):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter_state", self._splitter.saveState())

    def _quit(self):
        """File -> Quit: end the event loop, but not before saving the session.

        Quit must end the event loop rather than close the window -- on macOS the
        window is closable without quitting. It therefore never reaches
        closeEvent, so the layout write and the unsaved-edit guard are done here.
        """
        if not self._confirm_discard_if_modified():
            return
        self._save_session_layout()
        self.file_strip.stop()
        QApplication.instance().quit()

    def closeEvent(self, event):
        if not self._confirm_discard_if_modified():
            event.ignore()
            return
        self._save_session_layout()
        self.file_strip.stop()
        super().closeEvent(event)
