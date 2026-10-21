"""The About dialog: release identity and a copyable diagnostics block.

The dialog is the user-facing half of the version constant. It answers "which
build am I running?" and, with one click, produces the paste-ready environment
block a bug report needs.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout,
)

from dicomviewer.platform import monospace_font, resource_path
from dicomviewer.version import APP_NAME, __version__, diagnostics_text


class AboutDialog(QDialog):
    """Shows the application name, version and build environment."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setModal(True)

        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        icon = QLabel()
        # A missing or unreadable icon leaves the label empty rather than
        # costing the dialog the text beside it.
        pixmap = QIcon(resource_path("icon.svg")).pixmap(64, 64)
        if not pixmap.isNull():
            icon.setPixmap(pixmap)
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        header.addWidget(icon)

        titles = QVBoxLayout()
        name_label = QLabel(f"<b>{APP_NAME}</b>")
        titles.addWidget(name_label)

        self.version_label = QLabel(f"Version {__version__}")
        self.version_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        titles.addWidget(self.version_label)

        titles.addWidget(QLabel("DICOM tag browser and image viewer."))
        titles.addStretch(1)
        header.addLayout(titles, 1)
        layout.addLayout(header)

        self.diagnostics = QPlainTextEdit(diagnostics_text())
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setFont(monospace_font(11))
        layout.addWidget(self.diagnostics)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.copy_button = buttons.addButton(
            "Copy Diagnostics", QDialogButtonBox.ButtonRole.ActionRole)
        self.copy_button.clicked.connect(self._copy_diagnostics)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.resize(460, 320)

    def _copy_diagnostics(self):
        """Put the environment block on the clipboard for pasting into a report."""
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.diagnostics.toPlainText())
