"""QApplication subclass handling the macOS FileOpen event."""

from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication

from dicomviewer.app.window import DicomViewerApp


class DicomApplication(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self._window: DicomViewerApp | None = None

    def set_window(self, window: DicomViewerApp):
        self._window = window

    def event(self, event):
        from PyQt6.QtCore import QEvent
        if event.type() == QEvent.Type.FileOpen:
            path = event.file()
            if self._window and path:
                self._window.load_file(path)
            return True
        # macOS: reopen the window when the user clicks the Dock icon
        # (or otherwise activates the app) while the window is hidden.
        if event.type() == QEvent.Type.ApplicationActivate and self._window:
            if not self._window.isVisible():
                self._window.show()
            self._window.raise_()
            self._window.activateWindow()
        return super().event(event)
