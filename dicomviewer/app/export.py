"""Exporting what the window shows: the encapsulated PDF, and frames as PNG.

A mixin for the same reason as :mod:`dicomviewer.app.file_io`: the commands
need the window's widgets and parent the dialogs they raise.

None of this changes the open file, so none of it is gated by the session's
editing mode (SRS-043). It writes *other* files, and the one rule it holds to
as firmly as the save routine does is that the open DICOM file is never one of
them.
"""

import os

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QAction, QImage
from PySide6.QtWidgets import QFileDialog, QMessageBox

from dicomviewer.core.export import (
    export_stem, frame_file_name, frame_file_names, same_file,
    write_bytes_atomically,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.render.pdf import encapsulated_pdf_bytes

log = get_logger(__name__)

# How long the "Exported ..." confirmation stays in the status bar.
_STATUS_MS = 5000


def png_bytes(image: QImage) -> bytes:
    """Encode *image* as PNG in memory: pixels only, no text chunks."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("the PNG encoder rejected the frame")
    return bytes(buffer.data())


class ExportMixin:
    """File → Export: the document, the frame on screen, or every frame."""

    def _setup_export_actions(self, file_menu):
        """Add the three export commands to *file_menu*, disabled until a file
        that offers something to export is open."""
        self.export_pdf_action = QAction("Export Document as &PDF…", self)
        self.export_pdf_action.triggered.connect(self.export_pdf)
        self.export_pdf_action.setEnabled(False)
        file_menu.addAction(self.export_pdf_action)

        self.export_frame_action = QAction("Export &Frame as PNG…", self)
        self.export_frame_action.triggered.connect(self.export_frame)
        self.export_frame_action.setEnabled(False)
        file_menu.addAction(self.export_frame_action)

        self.export_frames_action = QAction("Export &All Frames as PNG…", self)
        self.export_frames_action.triggered.connect(self.export_all_frames)
        self.export_frames_action.setEnabled(False)
        file_menu.addAction(self.export_frames_action)

    def _update_export_actions(self):
        """Offer each export only when the open file has something for it."""
        has_pdf = (self._dataset is not None
                   and encapsulated_pdf_bytes(self._dataset) is not None)
        frames = self.image_panel.frame_count()
        self.export_pdf_action.setEnabled(has_pdf)
        self.export_frame_action.setEnabled(frames >= 1)
        self.export_frames_action.setEnabled(frames > 1)

    def _export_folder(self) -> str:
        return os.path.dirname(self.current_file) if self.current_file else ""

    def _refuse_overwriting_open_file(self, path: str) -> bool:
        """Warn and return True if *path* is the open DICOM file itself."""
        if not same_file(path, self.current_file):
            return False
        log.warning("Export refused: the target is the open DICOM file")
        QMessageBox.warning(
            self, "Export Refused",
            "The export would replace the DICOM file that is open.\n"
            "Choose another name.")
        return True

    def _export_failed(self, what: str, path: str, error: Exception):
        log.error("Could not export %s to %s: %s: %s",
                  what, path, type(error).__name__, error)
        QMessageBox.critical(self, "Export Failed",
                             f"Could not export the {what}:\n{error}")

    # ── The encapsulated PDF ──────────────────────────────────────────────────

    def export_pdf(self):
        """Write the encapsulated PDF, byte for byte, to a file the user names."""
        if self._dataset is None:
            return
        data = encapsulated_pdf_bytes(self._dataset)
        if data is None:
            return
        default = os.path.join(self._export_folder(),
                               export_stem(self.current_file) + ".pdf")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Document as PDF", default, "PDF Documents (*.pdf)")
        if not path:
            return
        if self._refuse_overwriting_open_file(path):
            return
        try:
            write_bytes_atomically(path, data)
        except Exception as e:
            self._export_failed("document", path, e)
            return
        log.info("Exported the encapsulated PDF (%d bytes) to %s", len(data), path)
        self.status_bar.showMessage(
            f"Exported {os.path.basename(path)}", _STATUS_MS)

    # ── Frames ────────────────────────────────────────────────────────────────

    def export_frame(self):
        """Write the frame on screen, as displayed, to a PNG the user names."""
        count = self.image_panel.frame_count()
        if count < 1:
            return
        index = self.image_panel.current_frame()
        name = frame_file_name(export_stem(self.current_file), index, count)
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Frame as PNG", os.path.join(self._export_folder(), name),
            "PNG Images (*.png)")
        if not path:
            return
        if self._refuse_overwriting_open_file(path):
            return
        try:
            write_bytes_atomically(path, png_bytes(self.image_panel.frame_image(index)))
        except Exception as e:
            self._export_failed("frame", path, e)
            return
        log.info("Exported frame %d of %d as PNG to %s", index + 1, count, path)
        self.status_bar.showMessage(
            f"Exported {os.path.basename(path)}", _STATUS_MS)

    def export_all_frames(self):
        """Write every frame, as displayed, to numbered PNGs in a chosen folder."""
        count = self.image_panel.frame_count()
        if count < 1:
            return
        folder = QFileDialog.getExistingDirectory(
            self, "Export All Frames to Folder", self._export_folder())
        if not folder:
            return

        paths = [os.path.join(folder, n)
                 for n in frame_file_names(export_stem(self.current_file), count)]
        if any(same_file(p, self.current_file) for p in paths):
            self._refuse_overwriting_open_file(self.current_file)
            return
        existing = [p for p in paths if os.path.exists(p)]
        if existing:
            resp = QMessageBox.question(
                self, "Replace Existing Files?",
                f"{len(existing)} of the {count} frame files already exist in "
                f"that folder.\nReplace them?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if resp != QMessageBox.StandardButton.Yes:
                return

        for index, path in enumerate(paths):
            try:
                write_bytes_atomically(
                    path, png_bytes(self.image_panel.frame_image(index)))
            except Exception as e:
                # Stop at the first failure and say how far it got: a folder
                # holding frames 1-40 of 90 must not pass for a complete set.
                self._export_failed(
                    f"frames (stopped at frame {index + 1} of {count}; "
                    f"{index} written)", path, e)
                return
        log.info("Exported %d frames as PNG to %s", count, folder)
        self.status_bar.showMessage(
            f"Exported {count} frames to {os.path.basename(folder) or folder}",
            _STATUS_MS)
