"""The main window: layout, menus, toolbar and signal wiring.

The behaviour that hangs off the window is grouped into mixins in this
package -- file IO, export, folder navigation, the recent-files list and
session state -- so that what is left here is construction and wiring.
"""

import sys

from PySide6.QtCore import Qt, QSettings, QSize, QTimer
from PySide6.QtGui import (
    QAction, QActionGroup, QDragEnterEvent, QDropEvent, QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenuBar,
    QSizePolicy, QSplitter, QStatusBar, QTabWidget, QToolBar, QToolButton,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.app.document import Document
from dicomviewer.app.export import ExportMixin
from dicomviewer.app.file_io import FileIoMixin
from dicomviewer.app.folder_nav import FolderNavMixin
from dicomviewer.app.recent import RecentFilesMixin
from dicomviewer.app.session import SessionMixin
from dicomviewer.diagnostics import get_logger
from dicomviewer.editing import (
    EDITING_ENV, EditingMode, resolve_editing, session_environment,
    set_editing_mode,
)
from dicomviewer.platform import key_hint
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.ui.about_dialog import AboutDialog
from dicomviewer.ui import theme as themes
from dicomviewer.ui.file_strip import FileStrip
from dicomviewer.ui.tags_panel import (
    HIDDEN, STATES, TAGS_PANEL_MIN_WIDTH, TAGS_SHOWN_SETTING, TAGS_STATE_SETTING,
    TAGS_WIDTH_SETTING, TagsDock, TagsPanel, TagsRail,
)
from dicomviewer.ui.header_strip import HeaderSummaryStrip
from dicomviewer.ui.icons import icon
from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.plain_text import plain_label
from dicomviewer.ui.problems_dialog import ProblemsDialog
from dicomviewer.ui.tag_tree import DicomTagTree
from dicomviewer.version import APP_NAME as _APP_NAME

log = get_logger(__name__)

#: Where the File menu's Enable Editing choice is remembered between sessions.
EDITING_SETTING = "editing_enabled"

#: A tag tree this many rows or larger waits FILTER_DEBOUNCE_MS after the last
#: keystroke before filtering; a smaller one filters as each key is typed.
FILTER_DEBOUNCE_ROWS = 5000
FILTER_DEBOUNCE_MS = 150


class DicomViewerApp(
    FileIoMixin, ExportMixin, FolderNavMixin, RecentFilesMixin, SessionMixin,
    QMainWindow,
):
    # Kept as a class attribute because the window and its mixins title
    # themselves from it; the string itself lives with the version constant.
    APP_NAME = _APP_NAME

    # The open file's state lives on self.document. These names are what the
    # mixins and their tests have always used, so they stay, as views onto it.
    current_file = property(lambda self: self.document.path,
                            lambda self, value: setattr(self.document, "path", value))
    _dataset = property(lambda self: self.document.dataset,
                        lambda self, value: setattr(self.document, "dataset", value))
    _modified = property(lambda self: self.document.modified,
                         lambda self, value: setattr(self.document, "modified", value))
    _dataset_context = property(lambda self: self.document.context,
                                lambda self, value: setattr(self.document, "context", value))

    def __init__(self):
        super().__init__()
        self.settings = QSettings("DicomViewer", "DicomViewer")
        # Resolved before anything is built, because what gets built depends on
        # it: with editing off the mutation commands are never created, so
        # there is nothing greyed-out for the user to ask about. Made the
        # session's mode here too, so that the mutation paths, which ask it for
        # themselves, get the answer these menus were built from.
        stored = (self.settings.value(EDITING_SETTING, type=bool)
                  if self.settings.contains(EDITING_SETTING) else None)
        self._editing_mode = set_editing_mode(
            resolve_editing(session_environment(), stored))
        # Applied before anything is built, so no widget is ever drawn in the
        # platform's own colours first and then repainted.
        self._theme = themes.theme_named(
            self.settings.value(themes.THEME_SETTING, themes.DEFAULT_THEME, type=str))
        themes.apply_theme(QApplication.instance(), self._theme)
        # The open file; every edit is announced through it, so each view is
        # refreshed whichever view made the edit.
        self.document = Document(self)
        self.document.edited.connect(self._on_document_edited)
        # Sibling DICOM files in the current file's folder, for ◀ ▶ browsing
        self._folder_files: list[str] = []
        self._folder_index: int = -1
        # (folder, modified time, when listed) of the listing above, for reuse.
        self._folder_scan: tuple[str, int, float] | None = None
        # A file is being read off the UI thread, and the one asked for meanwhile.
        self._loading = False
        self._pending_open: str | None = None
        self._setup_ui()
        self._setup_menus()
        self._setup_toolbar()
        self._restore_geometry()
        self.setAcceptDrops(True)

    # ── Session mode ──────────────────────────────────────────────────────────

    @property
    def editing_enabled(self) -> bool:
        """Whether this window may change the file it is showing.

        Read-only as a property: the mode changes only through
        :meth:`set_editing_enabled`, which rebuilds the menus and gestures the
        mode decides in the same step. A window switched any other way would
        offer commands it no longer honours.
        """
        return self._editing_mode.enabled

    def set_editing_enabled(self, enabled: bool) -> bool:
        """Switch between read-only and editing: File -> Enable Editing.

        Takes effect at once and is remembered for the next session. Leaving
        editing with unsaved edits asks first: saved, they are written while
        saving still exists; discarded, the file is read again, so the
        read-only window does not go on showing values the file does not
        hold. Returns False if the user cancels, leaving the mode as it was.
        """
        if enabled == self.editing_enabled:
            return True
        if not enabled and self._modified:
            if not self._confirm_discard_if_modified(reload=True):
                self.editing_action.setChecked(True)
                return False

        self._editing_mode = set_editing_mode(
            EditingMode(enabled=enabled, source="menu"))
        self.settings.setValue(EDITING_SETTING, enabled)
        self.editing_action.setChecked(enabled)
        self.tag_tree.set_editable(enabled)
        self._sector_panel.set_editable(enabled)
        if enabled:
            self._add_save_actions()
        else:
            self._remove_save_actions()
        self._show_mode()
        log.info("Mode: %s (from %s)",
                 self._editing_mode.label, self._editing_mode.source)
        return True

    # ── Theme ─────────────────────────────────────────────────────────────────

    @property
    def theme(self) -> themes.Theme:
        """The colour theme the application is drawn in."""
        return self._theme

    def set_theme(self, theme_id: str):
        """Draw the application in the theme *theme_id* names, and remember it.

        The whole application changes at once, menus and the toggle with it.
        The pixel area is black in either theme, so the image does not change.
        """
        self._theme = themes.theme_named(theme_id)
        themes.apply_theme(QApplication.instance(), self._theme)
        self.settings.setValue(themes.THEME_SETTING, self._theme.id)
        self.theme_actions[self._theme.id].setChecked(True)
        self._show_theme_toggle()
        log.info("Theme: %s", self._theme.name)

    def toggle_theme(self):
        """Switch to the other theme: the toolbar's sun and moon button."""
        self.set_theme("light" if self._theme.id == "dark" else "dark")

    def _show_theme_toggle(self):
        """Show the sun while dark and the moon while light, as the design does."""
        other = themes.THEMES["light" if self._theme.id == "dark" else "dark"]
        self.theme_toggle_action.setIcon(
            icon("sun" if self._theme.id == "dark" else "moon", self._theme["fg"]))
        self.theme_toggle_action.setText(f"Switch to {other.name}")
        self.theme_toggle_action.setToolTip(f"Switch to {other.name}")
        if hasattr(self, "tags_toggle_action"):
            self.tags_toggle_action.setIcon(icon("panel-tags", self._theme["fg"]))

    # ── UI Setup ──────────────────────────────────────────────────────────────

    def _setup_ui(self):
        self.setWindowTitle(self.APP_NAME)
        self.setMinimumSize(1100, 650)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # The shell: the title bar across the top, the activity rail down the
        # left and the status bar along the bottom stay where they are whatever
        # is open, so opening a file never moves the screen (redesign step 2).
        self.title_bar = QToolBar("Title bar")
        self.title_bar.setObjectName(themes.TITLE_BAR)
        self.title_bar.setMovable(False)
        self.title_bar.setFloatable(False)
        self.title_bar.setIconSize(QSize(16, 16))
        self.title_bar.setFixedHeight(themes.TITLE_BAR_HEIGHT)
        layout.addWidget(self.title_bar)

        # macOS keeps its menus in the screen's menu bar, where its users look
        # for them; elsewhere they open the title bar, as the design draws it.
        self._menubar = QMenuBar()
        if sys.platform == "darwin":
            self.setMenuBar(self._menubar)
        else:
            self.title_bar.addWidget(self._menubar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        layout.addLayout(body, stretch=1)

        # Empty until the panels it switches between exist: Explorer (step 16)
        # and PACS (step 18) each add their button with their panel.
        self.activity_rail = QWidget()
        self.activity_rail.setObjectName(themes.ACTIVITY_RAIL)
        self.activity_rail.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.activity_rail.setFixedWidth(themes.ACTIVITY_RAIL_WIDTH)
        body.addWidget(self.activity_rail)

        workspace = QVBoxLayout()
        workspace.setContentsMargins(0, 0, 0, 0)
        workspace.setSpacing(0)
        body.addLayout(workspace, stretch=1)
        layout = workspace

        # The folder's files as square previews, above the viewer (step 4).
        # Always there, empty until a file is open, so opening one does not
        # push the viewer down.
        self.file_strip = FileStrip()
        self.file_strip.file_requested.connect(self.load_file)
        layout.addWidget(self.file_strip)

        # Orients the reader before they face three thousand elements, so it
        # sits above both panels rather than inside either.
        self.header_strip = HeaderSummaryStrip()
        layout.addWidget(self.header_strip)

        # Horizontal splitter: image (left) | tags panel (right), the tags
        # beside the pixels they describe (redesign step 7).
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setChildrenCollapsible(False)

        # Tabbed view (Image / Sector Analysis)
        self._right_tabs = QTabWidget()

        self.image_panel = DicomImagePanel()
        self._right_tabs.addTab(self.image_panel, "Image")

        self._sector_panel = SectorPanel(editable=self.editing_enabled)
        self._sector_panel.data_modified.connect(
            lambda element: self._mark_modified(self._sector_panel, element))
        self._right_tabs.addTab(self._sector_panel, "Sector Analysis")

        self._splitter.addWidget(self._right_tabs)

        self.tag_tree = DicomTagTree(editable=self.editing_enabled)
        # Connected in either mode: a read-only tree does not emit, and
        # _on_edit_requested refuses for itself, so the mode can be switched
        # without rewiring.
        self.tag_tree.edit_requested.connect(self._on_edit_requested)
        self.tags_panel = TagsPanel(self.tag_tree)
        self.tags_panel.setMinimumWidth(TAGS_PANEL_MIN_WIDTH)
        self._splitter.addWidget(self.tags_panel)
        # Folded, the tags are a rail beside the splitter rather than in it: a
        # fixed-width strip has no business on a handle that drags (step 8).
        self.tags_rail = TagsRail()
        self.tags_dock = TagsDock(self.tags_panel, self.tags_rail, self._splitter, self)
        self.tags_dock.state_changed.connect(self._on_tags_state_changed)
        self.tags_dock.focus_leaving.connect(self.file_strip.focus_current)

        # A wider window widens the image; the panel keeps its width.
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)

        viewer = QHBoxLayout()
        viewer.setContentsMargins(0, 0, 0, 0)
        viewer.setSpacing(0)
        viewer.addWidget(self._splitter, stretch=1)
        viewer.addWidget(self.tags_rail)
        layout.addLayout(viewer, stretch=1)

        self.status_bar = QStatusBar()
        self.status_bar.setFixedHeight(themes.STATUS_BAR_HEIGHT)
        self.status_bar.setSizeGripEnabled(False)
        self.setStatusBar(self.status_bar)
        self.status_label = plain_label()
        self.status_bar.addWidget(self.status_label)
        # The modality, read from the file, beside the file it belongs to.
        self.modality_label = plain_label()
        self.modality_label.setToolTip("Modality (0008,0060)")
        self.status_bar.addWidget(self.modality_label)

        # Both modes say which one they are, at the quiet end of the status bar:
        # a session that is silent about it is a session in which "why is there
        # no Save?" and "did I just change this file?" are both open questions.
        self.mode_label = QLabel()
        self._show_mode()
        self.status_bar.addPermanentWidget(self.mode_label)

        self._show_placeholder()

    def _show_mode(self):
        """Say in the status bar which mode is in force, and how to change it."""
        self.mode_label.setText(self._editing_mode.label)
        self.mode_label.setToolTip(
            "Edits are written when you save. File → Enable Editing turns "
            "editing off."
            if self.editing_enabled else
            "This session cannot change files. File → Enable Editing, or "
            f"{EDITING_ENV}=1 at launch, enables editing."
        )

    def _show_placeholder(self):
        self.tag_tree.clear()
        placeholder = QTreeWidgetItem(["Open a DICOM file to view its tags", "", "", ""])
        placeholder.setForeground(0, self.tag_tree.palette().mid())
        self.tag_tree.invisibleRootItem().addChild(placeholder)

    def menuBar(self):
        """The window's menus, wherever the platform shows them.

        Overridden because outside macOS the menu bar lives in the title bar,
        not in the slot QMainWindow keeps for it, and the base class would
        make a second, empty one there if asked.
        """
        return self._menubar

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

        # Exports write other files, never the open one, so they exist in
        # both session modes -- a read-only session is exactly the one that
        # most needs a way to take the report out of the DICOM wrapper.
        file_menu.addSeparator()
        self._setup_export_actions(file_menu)

        # The mode switch, and under it the mutation commands, which exist only
        # while editing is enabled. Absent rather than disabled: a greyed-out
        # Save invites the question "why can I not save?", and the honest
        # answer is that this session is not for saving. The attributes are
        # still defined either way, so that anything reaching for them in the
        # wrong mode finds a stated absence and not a surprise.
        file_menu.addSeparator()
        self.editing_action = QAction("Enable &Editing", self)
        self.editing_action.setCheckable(True)
        self.editing_action.setChecked(self.editing_enabled)
        self.editing_action.triggered.connect(self.set_editing_enabled)
        file_menu.addAction(self.editing_action)
        self._file_menu = file_menu
        self._save_actions_end = file_menu.addSeparator()
        self.save_action = None
        self.save_as_action = None
        if self.editing_enabled:
            self._add_save_actions()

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

        # The filter field is the search box; this is the shortcut that reaches
        # it, so the core inspector gesture does not require the mouse.
        find_action = QAction("&Find Tag or Value…", self)
        find_action.setShortcut(QKeySequence.StandardKey.Find)
        find_action.triggered.connect(self._focus_filter)
        view_menu.addAction(find_action)

        view_menu.addSeparator()

        expand_all = QAction("Expand All", self)
        expand_all.setShortcut("Ctrl+Right")
        expand_all.triggered.connect(self.tag_tree.expandAll)
        view_menu.addAction(expand_all)

        collapse_all = QAction("Collapse All", self)
        collapse_all.setShortcut("Ctrl+Left")
        collapse_all.triggered.connect(self.tag_tree.collapseAll)
        view_menu.addAction(collapse_all)

        view_menu.addSeparator()
        # The title bar's toggle, also here for anyone who looks for it by name.
        self.tags_toggle_action = QAction("&Tags Panel", self)
        self.tags_toggle_action.setCheckable(True)
        self.tags_toggle_action.setChecked(True)
        self.tags_toggle_action.setToolTip("Hide or show the tags")
        self.tags_toggle_action.triggered.connect(lambda _checked: self.tags_dock.toggle())
        view_menu.addAction(self.tags_toggle_action)

        theme_menu = view_menu.addMenu("&Theme")
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        self.theme_actions: dict[str, QAction] = {}
        for theme in themes.THEMES.values():
            action = QAction(theme.name, self)
            action.setCheckable(True)
            action.setChecked(theme.id == self._theme.id)
            action.triggered.connect(
                lambda _checked, theme_id=theme.id: self.set_theme(theme_id))
            theme_group.addAction(action)
            theme_menu.addAction(action)
            self.theme_actions[theme.id] = action

        # Help
        help_menu = menubar.addMenu("&Help")

        self.about_action = QAction(f"About {self.APP_NAME}", self)
        # macOS moves an AboutRole item into the application menu, where the
        # platform's users look for it; elsewhere the role is ignored and it
        # stays in Help.
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.triggered.connect(self.show_about_dialog)
        help_menu.addAction(self.about_action)

        self.problems_action = QAction("Recent &Problems…", self)
        self.problems_action.triggered.connect(self.show_problems_dialog)
        help_menu.addAction(self.problems_action)

    def _add_save_actions(self):
        """Build Save and Save As, under the mode switch."""
        self.save_action = QAction("&Save", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(self.save_file)
        self.save_as_action = QAction("Save &As…", self)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.save_as_action.triggered.connect(self.save_file_as)
        for action in (self.save_action, self.save_as_action):
            # Enabled once there is a file to save, as load_file does too.
            action.setEnabled(self._dataset is not None)
            self._file_menu.insertAction(self._save_actions_end, action)

    def _remove_save_actions(self):
        """Take Save and Save As out of the menu, and out of existence."""
        for action in (self.save_action, self.save_as_action):
            self._file_menu.removeAction(action)
            # Unparented, the action goes with its last reference, and its
            # shortcut with it: absent, not merely hidden.
            action.setParent(None)
        self.save_action = None
        self.save_as_action = None

    def show_about_dialog(self):
        """Open the About dialog, naming this build's version."""
        AboutDialog(self).exec()

    def show_problems_dialog(self):
        """Open the Recent Problems dialog for the open file's context."""
        ProblemsDialog(self, dataset_context=self._dataset_context).exec()

    def _setup_toolbar(self):
        # The file and filter controls sit in the title bar until the regions
        # that take them over are built: the file strip (steps 4-5) and the
        # tags panel (steps 7-9).
        toolbar = self.title_bar

        open_btn = QAction("Open…", self)
        open_btn.setToolTip(
            "Open DICOM file" + key_hint(QKeySequence.StandardKey.Open))
        open_btn.triggered.connect(self.open_file_dialog)
        toolbar.addAction(open_btn)

        toolbar.addSeparator()

        # Browse between DICOM files in the same folder
        self.prev_action = QAction("◀", self)
        self.prev_action.setToolTip(
            "Previous file in folder" + key_hint("Alt+Left"))
        self.prev_action.setShortcut("Alt+Left")
        self.prev_action.setEnabled(False)
        self.prev_action.triggered.connect(lambda: self._navigate(-1))
        toolbar.addAction(self.prev_action)

        # The n / N counter lives at the file strip's right end (step 6).
        self.nav_label = self.file_strip.counter

        self.next_action = QAction("▶", self)
        self.next_action.setToolTip(
            "Next file in folder" + key_hint("Alt+Right"))
        self.next_action.setShortcut("Alt+Right")
        self.next_action.setEnabled(False)
        self.next_action.triggered.connect(lambda: self._navigate(1))
        toolbar.addAction(self.next_action)

        toolbar.addSeparator()

        # The filter and its match stepping live in the tags panel they act on
        # (redesign step 9), under its heading.
        filter_row = self.tags_panel.filter_row

        self.filter_box = QLineEdit()
        self.filter_box.setPlaceholderText("Filter tags")
        self.filter_box.setAccessibleName("Filter tags")
        self.filter_box.setToolTip("Matches a tag's name, number or value")
        self.filter_box.setClearButtonEnabled(True)
        self.filter_box.setMinimumWidth(120)
        self.filter_box.textChanged.connect(self._on_filter_changed)
        # Waits for a pause in typing before filtering a large tree.
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(FILTER_DEBOUNCE_MS)
        self._filter_timer.timeout.connect(self._apply_filter)
        # Enter steps to the next match, the habit every search field teaches.
        self.filter_box.returnPressed.connect(self._next_match)
        filter_row.addWidget(self.filter_box, stretch=1)

        # Step through the matches. Laid out ▲ count ▼ after the field,
        # vertical because these step down a list of rows.
        self.prev_match_action = QAction("▲", self)
        self.prev_match_action.setToolTip(
            "Previous match"
            + key_hint(QKeySequence.StandardKey.FindPrevious))
        self.prev_match_action.setShortcut(QKeySequence.StandardKey.FindPrevious)
        self.prev_match_action.setEnabled(False)
        self.prev_match_action.triggered.connect(self._previous_match)
        # Also the window's, so F3 and Shift+F3 work while the panel is folded.
        self.addAction(self.prev_match_action)
        filter_row.addWidget(self._match_button(self.prev_match_action))

        self.match_label = QLabel("")
        self.match_label.setObjectName(themes.MUTED_TEXT)
        self.match_label.setMinimumWidth(44)
        self.match_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.match_label.setToolTip("Rows matching the filter")
        filter_row.addWidget(self.match_label)

        self.next_match_action = QAction("▼", self)
        self.next_match_action.setToolTip(
            "Next match" + key_hint(QKeySequence.StandardKey.FindNext))
        self.next_match_action.setShortcut(QKeySequence.StandardKey.FindNext)
        self.next_match_action.setEnabled(False)
        self.next_match_action.triggered.connect(self._next_match)
        self.addAction(self.next_match_action)
        filter_row.addWidget(self._match_button(self.next_match_action))

        self.tag_tree.matches_changed.connect(self._on_matches_changed)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        # Hides or shows the tags (step 8), beside the theme toggle as the
        # design's title bar has its panel toggles.
        toolbar.addAction(self.tags_toggle_action)

        # The theme toggle sits at the far end, where the design's title bar
        # keeps it; View -> Theme names both themes for anyone looking there.
        self.theme_toggle_action = QAction(self)
        self.theme_toggle_action.triggered.connect(self.toggle_theme)
        toolbar.addAction(self.theme_toggle_action)
        self._show_theme_toggle()

    @staticmethod
    def _match_button(action: QAction) -> QToolButton:
        button = QToolButton()
        button.setDefaultAction(action)
        button.setAutoRaise(True)
        button.setFixedSize(24, 24)
        return button

    # ── Filter ────────────────────────────────────────────────────────────────

    def _on_filter_changed(self, text: str):
        # A small tree filters as each key is typed. A large one waits for a
        # pause, so typing a word costs one pass over the tree, not one per
        # letter; clearing the field always applies at once.
        if text.strip() and self.tag_tree.row_count >= FILTER_DEBOUNCE_ROWS:
            self._filter_timer.start()
        else:
            self._filter_timer.stop()
            self.tag_tree.filter(text)

    def _apply_filter(self):
        """Run a filter that is still waiting for a pause in typing."""
        self._filter_timer.stop()
        self.tag_tree.filter(self.filter_box.text())

    def _next_match(self):
        if self._filter_timer.isActive():
            self._apply_filter()        # Enter before the pause: filter first
        if self.tag_tree.match_count:
            self.tags_dock.reveal()     # stepping onto a row it cannot see is no use
        self.tag_tree.next_match()

    def _previous_match(self):
        if self._filter_timer.isActive():
            self._apply_filter()
        if self.tag_tree.match_count:
            self.tags_dock.reveal()
        self.tag_tree.previous_match()

    def _on_matches_changed(self, position: int, count: int):
        """Report the match set beside the filter field.

        Nothing matching is said once, in the panel, in place of the rows.
        """
        filtering = bool(self.filter_box.text().strip())
        self.tags_panel.show_no_match(filtering and count == 0)
        if not filtering or count == 0:
            self.match_label.setText("")
        elif position == 0:
            # Matched but not yet stepped into: the total is the useful number.
            self.match_label.setText(f"{count} match{'' if count == 1 else 'es'}")
        else:
            self.match_label.setText(f"{position} / {count}")

        self.prev_match_action.setEnabled(count > 0)
        self.next_match_action.setEnabled(count > 0)

    def _focus_filter(self):
        """Put the cursor in the filter field, selecting what is already there.

        A search wants its results seen, so a folded or hidden panel opens.
        """
        self.tags_dock.reveal()
        self.filter_box.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.filter_box.selectAll()

    # ── Tags panel ────────────────────────────────────────────────────────────

    def _on_tags_state_changed(self, state: str):
        """Keep the toggle in step with the panel, and remember the state."""
        self.tags_toggle_action.setChecked(state != HIDDEN)
        self.settings.setValue(TAGS_STATE_SETTING, state)
        self.settings.setValue(TAGS_SHOWN_SETTING, self.tags_dock.shown_state)
        self._save_tags_width()

    def _save_tags_width(self):
        if self.tags_dock.panel_width >= TAGS_PANEL_MIN_WIDTH:
            self.settings.setValue(TAGS_WIDTH_SETTING, self.tags_dock.panel_width)

    def _restore_tags_state(self):
        state = self.settings.value(TAGS_STATE_SETTING)
        if state in STATES:
            self.tags_dock.restore(state, self.settings.value(TAGS_SHOWN_SETTING),
                                   self.settings.value(TAGS_WIDTH_SETTING))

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
