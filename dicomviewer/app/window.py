"""The main window: layout, menus, toolbar and signal wiring.

The behaviour that hangs off the window is grouped into mixins in this
package -- file IO, folder navigation, the recent-files list and session
state -- so that what is left here is construction and wiring.
"""

from PyQt6.QtCore import Qt, QSettings, QSize
from PyQt6.QtGui import QAction, QDragEnterEvent, QDropEvent, QIcon, QKeySequence
from PyQt6.QtWidgets import (
    QLabel, QLineEdit, QMainWindow, QSizePolicy, QSplitter, QStatusBar,
    QTabWidget, QToolBar, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.app.file_io import FileIoMixin
from dicomviewer.app.folder_nav import FolderNavMixin
from dicomviewer.app.recent import RecentFilesMixin
from dicomviewer.app.session import SessionMixin
from dicomviewer.platform import _key_hint, _resource_path
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.ui.about_dialog import AboutDialog
from dicomviewer.ui.header_strip import HeaderSummaryStrip
from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.tag_tree import DicomTagTree
from dicomviewer.version import APP_NAME as _APP_NAME


class DicomViewerApp(
    FileIoMixin, FolderNavMixin, RecentFilesMixin, SessionMixin, QMainWindow,
):
    # Kept as a class attribute because the window and its mixins title
    # themselves from it; the string itself lives with the version constant.
    APP_NAME = _APP_NAME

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

        # Orients the reader before they face three thousand elements, so it
        # sits above both panels rather than inside either.
        self.header_strip = HeaderSummaryStrip()
        layout.addWidget(self.header_strip)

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

        # Help
        help_menu = menubar.addMenu("&Help")

        self.about_action = QAction(f"About {self.APP_NAME}", self)
        # macOS moves an AboutRole item into the application menu, where the
        # platform's users look for it; elsewhere the role is ignored and it
        # stays in Help.
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.triggered.connect(self.show_about_dialog)
        help_menu.addAction(self.about_action)

    def show_about_dialog(self):
        """Open the About dialog, naming this build's version."""
        AboutDialog(self).exec()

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

    # ── Filter ────────────────────────────────────────────────────────────────

    def _on_filter_changed(self, text: str):
        self.tag_tree.filter(text)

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
