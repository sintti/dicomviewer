"""Window geometry, splitter layout and shutdown, persisted through QSettings."""

from PySide6.QtWidgets import QApplication

from dicomviewer.ui.tags_panel import TAGS_PANEL_WIDTH
from dicomviewer.ui.theme import ACTIVITY_RAIL_WIDTH

#: Where the image | tags split is kept. The tag tree used to sit on the left
#: under "splitter_state"; that state would now size the panels the wrong way
#: round, so the new layout starts from its default under a new key.
SPLITTER_KEY = "splitter_state_tags_right"


class SessionMixin:
    """Restores and saves the session layout, and guards the exit paths."""

    def _restore_geometry(self):
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.resize(1400, 800)

        splitter_state = self.settings.value(SPLITTER_KEY)
        if splitter_state:
            self._splitter.restoreState(splitter_state)
        else:
            # The tags panel at its design width, the image taking the rest.
            # Sized before the first layout, so from the window, less the rail.
            total = self.width() - ACTIVITY_RAIL_WIDTH
            self._splitter.setSizes([total - TAGS_PANEL_WIDTH, TAGS_PANEL_WIDTH])
        self._restore_tags_state()

    def _save_session_layout(self):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue(SPLITTER_KEY, self._splitter.saveState())
        self._save_tags_width()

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
