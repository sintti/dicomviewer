#!/usr/bin/env python3
"""DICOM Viewer - Tag browser and image viewer."""

import sys
import os
import re
import json
import math
import tempfile
from pathlib import Path

import numpy as np
import pydicom
from pydicom.sequence import Sequence
from pydicom.multival import MultiValue
import fitz  # PyMuPDF – PDF rendering

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTreeWidget, QTreeWidgetItem, QToolBar, QStatusBar, QFileDialog,
    QLineEdit, QLabel, QSizePolicy, QHeaderView, QMessageBox,
    QSplitter, QScrollArea, QPushButton, QSlider, QFrame,
    QDialog, QDialogButtonBox, QPlainTextEdit, QFormLayout, QTabWidget,
    QInputDialog
)
from PyQt6.QtCore import Qt, QSize, QSettings, pyqtSignal, QRectF
from PyQt6.QtGui import (
    QAction, QDragEnterEvent, QDropEvent, QFont, QFontDatabase, QIcon,
    QKeySequence, QPixmap, QImage,
    QPainter, QPen, QBrush, QColor
)


from dicomviewer.compat import (
    apply_color_lut, apply_modality_lut, convert_color_space,
    _DECODER_CONVERTS_YBR,
)
from dicomviewer.render.pdf import _is_encapsulated_pdf, render_pdf_frames
from dicomviewer.render.pixmap import (
    _window_value, _palette_to_rgb8, _FramePixmaps, array_to_qpixmap,
)
from dicomviewer.platform import _monospace_font, _key_hint, _resource_path
from dicomviewer.core.paths import DICOM_EXTS, _natural_key, _is_browsable
from dicomviewer.core.values import (
    MAX_VALUE_LENGTH, BINARY_VRS, NUMERIC_VRS, NA_VALUE,
    _is_na, _parse_sector_value, format_value, tag_str, value_to_edit_str,
    _lenient_float, _has_na, _set_element_value, parse_edit_str,
)


from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.tag_edit_dialog import TagEditDialog
from dicomviewer.ui.tag_tree import DicomTagTree

from dicomviewer.sectors.panel import SectorPanel


# ── Main Window ───────────────────────────────────────────────────────────────

class DicomViewerApp(QMainWindow):
    APP_NAME = "DICOM Viewer"
    MAX_RECENT = 10

    def __init__(self):
        super().__init__()
        self.settings = QSettings("DicomViewer", "DicomViewer")
        self.current_file: str | None = None
        self._dataset = None
        self._modified = False
        # Sibling DICOM files in the current file's folder, for ◀ ▶ browsing
        self._folder_files: list[str] = []
        self._folder_index: int = -1
        self._setup_ui()
        self._setup_menus()
        self._setup_toolbar()
        self._restore_geometry()
        self.setAcceptDrops(True)

    # ── UI Setup ──────────────────────────────────────────────────────────────

    def _setup_ui(self):
        self.setWindowTitle(self.APP_NAME)
        self.setMinimumSize(1100, 650)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Horizontal splitter: tag tree (left) | image panel (right)
        self._splitter = QSplitter(Qt.Orientation.Horizontal)

        self.tag_tree = DicomTagTree()
        self.tag_tree.edit_requested.connect(self._on_edit_requested)
        self._splitter.addWidget(self.tag_tree)

        # Right side: tabbed view (Image / Sector Analysis)
        self._right_tabs = QTabWidget()

        self.image_panel = DicomImagePanel()
        self._right_tabs.addTab(self.image_panel, "Image")

        self._sector_panel = SectorPanel()
        self._sector_panel.data_modified.connect(self._mark_modified)
        self._right_tabs.addTab(self._sector_panel, "Sector Analysis")

        self._splitter.addWidget(self._right_tabs)

        # Default ratio 40 / 60
        self._splitter.setStretchFactor(0, 2)
        self._splitter.setStretchFactor(1, 3)

        layout.addWidget(self._splitter)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel()
        self.status_bar.addWidget(self.status_label)

        self._show_placeholder()

    def _show_placeholder(self):
        self.tag_tree.clear()
        placeholder = QTreeWidgetItem(["Open a DICOM file to view its tags", "", "", ""])
        placeholder.setForeground(0, self.tag_tree.palette().mid())
        self.tag_tree.invisibleRootItem().addChild(placeholder)

    def _setup_menus(self):
        menubar = self.menuBar()

        # File
        file_menu = menubar.addMenu("&File")

        open_action = QAction("&Open…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_action)

        file_menu.addSeparator()
        self.recent_menu = file_menu.addMenu("Open &Recent")
        self._update_recent_menu()

        file_menu.addSeparator()
        self.save_action = QAction("&Save", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(self.save_file)
        self.save_action.setEnabled(False)
        file_menu.addAction(self.save_action)

        self.save_as_action = QAction("Save &As…", self)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.save_as_action.triggered.connect(self.save_file_as)
        self.save_as_action.setEnabled(False)
        file_menu.addAction(self.save_as_action)

        file_menu.addSeparator()
        clear_recent = QAction("Clear Recent Files", self)
        clear_recent.triggered.connect(self._clear_recent)
        file_menu.addAction(clear_recent)

        file_menu.addSeparator()
        close_action = QAction("&Close Window", self)
        close_action.setShortcut(QKeySequence.StandardKey.Close)
        close_action.triggered.connect(self.close)
        file_menu.addAction(close_action)

        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self._quit)
        file_menu.addAction(quit_action)

        # View
        view_menu = menubar.addMenu("&View")

        expand_all = QAction("Expand All", self)
        expand_all.setShortcut("Ctrl+Right")
        expand_all.triggered.connect(self.tag_tree.expandAll)
        view_menu.addAction(expand_all)

        collapse_all = QAction("Collapse All", self)
        collapse_all.setShortcut("Ctrl+Left")
        collapse_all.triggered.connect(self.tag_tree.collapseAll)
        view_menu.addAction(collapse_all)

    def _setup_toolbar(self):
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        self.addToolBar(toolbar)

        open_btn = QAction("Open…", self)
        open_btn.setToolTip(
            "Open DICOM file" + _key_hint(QKeySequence.StandardKey.Open))
        open_btn.triggered.connect(self.open_file_dialog)
        toolbar.addAction(open_btn)

        toolbar.addSeparator()

        # Browse between DICOM files in the same folder
        self.prev_action = QAction("◀", self)
        self.prev_action.setToolTip(
            "Previous file in folder" + _key_hint("Alt+Left"))
        self.prev_action.setShortcut("Alt+Left")
        self.prev_action.setEnabled(False)
        self.prev_action.triggered.connect(lambda: self._navigate(-1))
        toolbar.addAction(self.prev_action)

        self.nav_label = QLabel("")
        self.nav_label.setMinimumWidth(64)
        self.nav_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nav_label.setToolTip("Position of the open file within its folder")
        toolbar.addWidget(self.nav_label)

        self.next_action = QAction("▶", self)
        self.next_action.setToolTip(
            "Next file in folder" + _key_hint("Alt+Right"))
        self.next_action.setShortcut("Alt+Right")
        self.next_action.setEnabled(False)
        self.next_action.triggered.connect(lambda: self._navigate(1))
        toolbar.addAction(self.next_action)

        toolbar.addSeparator()

        toolbar.addWidget(QLabel(" Filter: "))

        self.filter_box = QLineEdit()
        self.filter_box.setPlaceholderText("Tag, name, or value…")
        self.filter_box.setClearButtonEnabled(True)
        self.filter_box.setMinimumWidth(250)
        self.filter_box.textChanged.connect(self._on_filter_changed)
        toolbar.addWidget(self.filter_box)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

    # ── File Opening ──────────────────────────────────────────────────────────

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open DICOM File", "",
            "DICOM Files (*.dcm *.DCM *.dicom *.DICOM);;All Files (*)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str):
        path = str(Path(path).resolve())
        if not os.path.isfile(path):
            QMessageBox.warning(self, "File Not Found", f"Could not find:\n{path}")
            return

        # Every way of switching files funnels through here, so this is the single
        # place the unsaved-edit guard has to run. It no-ops when nothing is dirty.
        if not self._confirm_discard_if_modified():
            return

        try:
            ds = pydicom.dcmread(path, force=True)
        except Exception as e:
            QMessageBox.critical(self, "Error Reading File", f"Could not read DICOM file:\n{e}")
            return

        self.current_file = path
        self._dataset = ds
        self._modified = False
        filename = os.path.basename(path)
        self.setWindowTitle(f"{filename} — {self.APP_NAME}")

        self.filter_box.blockSignals(True)
        self.filter_box.clear()
        self.filter_box.blockSignals(False)

        self.tag_tree.populate(ds)
        self.image_panel.load_dataset(ds)
        has_sector_data = self._sector_panel.load_dataset(ds)
        # Show whichever tab is more useful for this file
        self._right_tabs.setCurrentIndex(1 if has_sector_data else 0)

        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)

        file_size = os.path.getsize(path)
        tag_count = len(ds)
        self.status_label.setText(
            f"{path}   |   {file_size:,} bytes   |   {tag_count} top-level tags"
        )
        self._add_to_recent(path)
        self._scan_folder(path)

    # ── Folder Browsing (◀ ▶) ───────────────────────────────────────────────────

    # Kept as thin delegators to the module-level free functions so existing
    # call sites and tests that target either form keep working. (DICOM_EXTS
    # itself now lives only at module scope, next to _is_browsable/_natural_key.)
    _natural_key = staticmethod(_natural_key)

    def _is_browsable(self, name: str) -> bool:
        return _is_browsable(name)

    def _scan_folder(self, path: str):
        """Build the sorted list of sibling DICOM files and locate `path` in it."""
        folder = os.path.dirname(path)
        try:
            names = os.listdir(folder)
        except OSError:
            self._folder_files = [path]
            self._folder_index = 0
            self._update_nav_state()
            return

        files = [
            os.path.join(folder, n) for n in names
            if self._is_browsable(n) and os.path.isfile(os.path.join(folder, n))
        ]
        if path not in files:
            # The open file has an unusual extension — include it anyway.
            files.append(path)
        files.sort(key=lambda p: self._natural_key(os.path.basename(p)))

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

    def _confirm_discard_if_modified(self) -> bool:
        """Prompt to save/discard unsaved edits. Returns False to cancel the switch."""
        if not self._modified:
            return True
        resp = QMessageBox.question(
            self, "Unsaved Changes",
            "You have unsaved changes to this file.\nSave before switching?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if resp == QMessageBox.StandardButton.Cancel:
            return False
        if resp == QMessageBox.StandardButton.Save:
            self.save_file()
            # Abort the switch if the save was cancelled or failed.
            return not self._modified
        return True  # Discard

    # ── Filter ────────────────────────────────────────────────────────────────

    def _on_filter_changed(self, text: str):
        self.tag_tree.filter(text)

    # ── Tag Editing ───────────────────────────────────────────────────────────

    def _on_edit_requested(self, element, tree_item: QTreeWidgetItem):
        dlg = TagEditDialog(element, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        new_value = dlg.get_result_value()
        _set_element_value(element, new_value)

        # Refresh the Value column in the tree
        tree_item.setText(3, format_value(element))

        # For SQ, rebuild children so the tree reflects structural changes
        if element.VR == "SQ":
            # Remove old child nodes
            while tree_item.childCount():
                tree_item.removeChild(tree_item.child(0))
            # Re-populate children
            if element.value:
                for i, seq_item in enumerate(element.value):
                    seq_node = QTreeWidgetItem([f"Item {i}", "", "", ""])
                    seq_node.setForeground(0, self.tag_tree.palette().mid())
                    tree_item.addChild(seq_node)
                    self.tag_tree.populate(seq_item, seq_node)
            tree_item.setExpanded(True)

        # The edited value may no longer match the active filter (or may now
        # match it), so re-apply the filter against the refreshed row.
        self.tag_tree.reapply_filter()

        self._mark_modified()

    def _mark_modified(self):
        self._modified = True
        if self.current_file:
            filename = os.path.basename(self.current_file)
            self.setWindowTitle(f"• {filename} — {self.APP_NAME}")

    # ── Save ──────────────────────────────────────────────────────────────────

    def save_file(self):
        if self._dataset is None:
            return
        if not self.current_file:
            self.save_file_as()
            return
        if not self._modified:
            return      # nothing to write; do not rewrite the original for no reason
        self._write_dataset(self.current_file)

    def save_file_as(self):
        if self._dataset is None:
            return
        default = self.current_file or ""
        path, _ = QFileDialog.getSaveFileName(
            self, "Save DICOM File As", default,
            "DICOM Files (*.dcm *.dicom);;All Files (*)"
        )
        if path:
            self._write_dataset(path)

    def _write_dataset(self, path: str):
        previous_file = self.current_file
        # Write to a temp file alongside the target, then atomically replace it, so a
        # failure part-way through encoding can never truncate the original file.
        directory = os.path.dirname(os.path.abspath(path))
        try:
            fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".dcmsave-", suffix=".tmp")
            os.close(fd)
        except Exception as e:
            QMessageBox.critical(self, "Save Failed", f"Could not create temp file:\n{e}")
            return

        try:
            self._dataset.save_as(tmp_path)
            # mkstemp creates the temp 0600; carry the target's own mode across so a
            # save does not silently tighten permissions on an existing file.
            if os.path.exists(path):
                try:
                    os.chmod(tmp_path, os.stat(path).st_mode & 0o7777)
                except OSError:
                    pass
            os.replace(tmp_path, path)
        except Exception as e:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            QMessageBox.critical(self, "Save Failed", f"Could not save file:\n{e}")
            return

        folder_changed = os.path.dirname(path) != os.path.dirname(previous_file or "")
        self.current_file = path
        self._modified = False
        filename = os.path.basename(path)
        self.setWindowTitle(f"{filename} — {self.APP_NAME}")
        file_size = os.path.getsize(path)
        tag_count = len(self._dataset)
        self.status_label.setText(
            f"{path}   |   {file_size:,} bytes   |   {tag_count} top-level tags"
        )
        self._add_to_recent(path)
        if folder_changed:
            # Save As into another directory: the sibling list and the prev/next
            # targets still describe the directory we came from.
            self._scan_folder(path)

    # ── Recent Files ──────────────────────────────────────────────────────────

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
            action.setToolTip(path)
            action.setData(path)
            action.triggered.connect(lambda checked, p=path: self.load_file(p))
            self.recent_menu.addAction(action)

    # ── Drag & Drop ───────────────────────────────────────────────────────────

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls and urls[0].isLocalFile():
                event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if urls:
            self.load_file(urls[0].toLocalFile())

    # ── Window State ──────────────────────────────────────────────────────────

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
        QApplication.instance().quit()

    def closeEvent(self, event):
        if not self._confirm_discard_if_modified():
            event.ignore()
            return
        self._save_session_layout()
        super().closeEvent(event)


# ── Application ───────────────────────────────────────────────────────────────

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


def main():
    app = DicomApplication(sys.argv)
    app.setApplicationName("DicomViewer")
    app.setOrganizationName("DicomViewer")
    app.setApplicationDisplayName("DICOM Viewer")
    app.setWindowIcon(QIcon(_resource_path("icon.svg")))

    # macOS: closing the window (red dot / Cmd+W) should not quit the app —
    # it stays running in the Dock, and reactivating reopens the window.
    # Other platforms keep the standard "quit on last window closed" behavior.
    if sys.platform == "darwin":
        app.setQuitOnLastWindowClosed(False)

    window = DicomViewerApp()
    app.set_window(window)
    window.show()

    # Headless self-test seam: when DICOMVIEWER_SELFTEST is set, replace the
    # blocking message boxes with stdout-printing shims, report the window
    # title / tree state once the event loop is running, then quit. Lets a
    # subprocess exercise the command-line argument path without a hung loop.
    if os.environ.get("DICOMVIEWER_SELFTEST"):
        _install_selftest_hooks(app, window)

    # Platforms pass option tokens of their own here (macOS' -psn_0_... among
    # them) and those must not pop a dialog. Anything not shaped like an option
    # is treated as a path, so a genuine but missing path still reports itself
    # rather than being swallowed.
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        window.load_file(sys.argv[1])

    sys.exit(app.exec())


def _install_selftest_hooks(app, window):
    from PyQt6.QtCore import QTimer

    def _shim(*args, **kwargs):
        title = args[1] if len(args) > 1 else kwargs.get("title", "")
        print(f"DIALOG={title}", flush=True)
        return QMessageBox.StandardButton.Ok

    for _name in ("warning", "critical", "information", "question"):
        setattr(QMessageBox, _name, staticmethod(_shim))

    def _report():
        root = window.tag_tree.invisibleRootItem()
        row0 = root.child(0).text(0) if root.childCount() else ""
        print(f"TITLE={window.windowTitle()}", flush=True)
        print(f"TREE_ROW0={row0}", flush=True)
        app.quit()

    QTimer.singleShot(0, _report)


if __name__ == "__main__":
    main()
