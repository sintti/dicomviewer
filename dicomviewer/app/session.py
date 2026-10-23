"""Window geometry, splitter layout and shutdown, persisted through QSettings."""

from PySide6.QtWidgets import QApplication

from dicomviewer.app import settings_store
from dicomviewer.ui.tags_panel import TAGS_PANEL_WIDTH
from dicomviewer.ui.theme import ACTIVITY_RAIL_WIDTH

#: Where the image | tags split is kept. The tag tree used to sit on the left
#: under "splitter_state"; that state would now size the panels the wrong way
#: round, so the new layout starts from its default under a new key, and the
#: settings migration drops the old one.
SPLITTER_KEY = settings_store.SPLITTER.key


class SessionMixin:
    """Restores and saves the session layout, and guards the exit paths."""

    @property
    def restores_session(self) -> bool:
        """Whether a window opens where the last one was, its slots as they
        were (the settings' General); off, at the design's size and layout."""
        return self.store.get(settings_store.RESTORE_SESSION)

    def _restore_geometry(self):
        geometry = (self.store.get(settings_store.GEOMETRY)
                    if self.restores_session else None)
        if geometry is not None:
            self.restoreGeometry(geometry)
        else:
            self.resize(1400, 800)

        for slot in self.slots:
            self._restore_slot(slot)

    def _restore_slot(self, slot):
        """Put *slot*'s image | tags split and tags as a previous session left them.

        Each slot's are its own, slot A's under the keys they always had.
        """
        splitter_state = (self.store.get(settings_store.SPLITTER.for_slot(slot.letter))
                          if self.restores_session else None)
        if splitter_state is not None:
            slot.splitter.restoreState(splitter_state)
        else:
            # The tags panel at its design width, the image taking the rest.
            # Sized before the first layout, so from the window, less the
            # rail; every slot but the first shares the width with another.
            total = (self.width() - ACTIVITY_RAIL_WIDTH) // (1 if slot is self.slots[0] else 2)
            slot.splitter.setSizes([total - TAGS_PANEL_WIDTH, TAGS_PANEL_WIDTH])
        self._restore_tags_state(slot)

    def _save_session_layout(self):
        self.store.set(settings_store.GEOMETRY, self.saveGeometry())
        for slot in self.slots:
            self.store.set(settings_store.SPLITTER.for_slot(slot.letter),
                           slot.splitter.saveState())
        self._save_tags_width()

    def _quit(self):
        """File -> Quit: end the event loop, but not before saving the session.

        Quit must end the event loop rather than close the window -- on macOS the
        window is closable without quitting. It therefore never reaches
        closeEvent, so the layout write and the unsaved-edit guard are done here.
        """
        if not self._confirm_discard_everywhere():
            return
        self._save_session_layout()
        self.file_strip.stop()
        self.explorer.studies.shutdown()
        self._watch_clicks(False)
        self.pacs_retrieved.discard()
        QApplication.instance().quit()

    def closeEvent(self, event):
        if not self._confirm_discard_everywhere():
            event.ignore()
            return
        self._save_session_layout()
        self.file_strip.stop()
        self.explorer.studies.shutdown()
        self._watch_clicks(False)
        self.pacs_retrieved.discard()       # retrieved studies are not kept
        super().closeEvent(event)
