"""The main window: layout, menus, toolbar and signal wiring.

The behaviour that hangs off the window is grouped into mixins in this
package -- file IO, export, folder navigation, the recent-files list and
session state -- so that what is left here is construction and wiring.
"""

import os
import sys

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QToolBar,
    QToolButton,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dicomviewer.app.differences import DifferencesMixin
from dicomviewer.app.export import ExportMixin
from dicomviewer.app.file_io import INTENDED_USE_NOTICE, FileIoMixin
from dicomviewer.app.folder_nav import FolderNavMixin
from dicomviewer.app.history import HistoryMixin
from dicomviewer.app.pacs import PacsMixin
from dicomviewer.app.presets import PresetsMixin
from dicomviewer.app.problems import ProblemsMixin
from dicomviewer.app.recent import RecentFilesMixin
from dicomviewer.app.session import SessionMixin
from dicomviewer.app.settings import SettingsMixin
from dicomviewer.app.viewing import ViewingMixin
from dicomviewer.app import settings_store
from dicomviewer.app.slot import SLOT_LETTERS, Slot, SlotGrid
from dicomviewer.app.studies import StudiesMixin
from dicomviewer.diagnostics import get_logger
from dicomviewer.editing import (
    EDITING_ENV,
    EditingMode,
    resolve_editing,
    session_environment,
    set_editing_mode,
)
from dicomviewer.pacs.servers import ServerStore
from dicomviewer.platform import key_hint
from dicomviewer.ui import theme as themes
from dicomviewer.ui.about_dialog import AboutDialog
from dicomviewer.ui.explorer import ExplorerPanel
from dicomviewer.ui.file_strip import FileStrip
from dicomviewer.ui.header_strip import HeaderSummaryStrip
from dicomviewer.ui.image_panel import SCROLL, WINDOW
from dicomviewer.ui.icons import icon
from dicomviewer.ui.pacs import PacsPage
from dicomviewer.ui.plain_text import ElidedLabel, plain_label
from dicomviewer.ui.problems_dialog import ProblemsDialog
from dicomviewer.ui.tags_panel import HIDDEN, TAGS_PANEL_MIN_WIDTH
from dicomviewer.ui.tool_rail import ToolRail
from dicomviewer.version import APP_NAME as _APP_NAME

log = get_logger(__name__)

#: Where the File menu's Enable Editing choice is remembered between sessions.
EDITING_SETTING = settings_store.EDITING.key

#: A tag tree this many rows or larger waits FILTER_DEBOUNCE_MS after the last
#: keystroke before filtering; a smaller one filters as each key is typed.
FILTER_DEBOUNCE_ROWS = 5000
FILTER_DEBOUNCE_MS = 150

#: The layouts the switcher offers, by how many slots each shows, in the
#: switcher's order (redesign steps 11 and 13): one, two, a 2 by 2 grid, and
#: one large beside two small. Where the chosen layout is remembered.
LAYOUTS = settings_store.LAYOUTS
LAYOUT_NAMES = {1: "&One Slot", 2: "&Two Slots", 4: "&Four Slots",
                3: "One &Large, Two Small"}
LAYOUT_ICONS = {1: "layout-1", 2: "layout-2", 4: "layout-4", 3: "layout-1-2"}
LAYOUT_SETTING = settings_store.LAYOUT.key
#: Which side of the slots the tool rail docks on, and whether it is shown.
LEFT, RIGHT = settings_store.LEFT, settings_store.RIGHT
TOOLS_SIDES = settings_store.TOOLS_SIDES
TOOLS_SIDE_NAMES = {LEFT: "&Left", RIGHT: "&Right"}
TOOLS_SIDE_SETTING = settings_store.TOOLS_SIDE.key
TOOLS_SHOWN_SETTING = settings_store.TOOLS_SHOWN.key
#: The folder chosen in the explorer, and whether the explorer is open.
EXPLORER_ROOT_SETTING = settings_store.EXPLORER_ROOT.key
EXPLORER_SHOWN_SETTING = settings_store.EXPLORER_SHOWN.key


class DicomViewerApp(
    FileIoMixin, ExportMixin, FolderNavMixin, RecentFilesMixin, SessionMixin,
    PacsMixin, PresetsMixin, ProblemsMixin, DifferencesMixin, SettingsMixin, ViewingMixin,
    StudiesMixin, HistoryMixin, QMainWindow,
):
    # Kept as a class attribute because the window and its mixins title
    # themselves from it; the string itself lives with the version constant.
    APP_NAME = _APP_NAME

    # A file and its views live in a slot (redesign step 10); the window acts
    # on one, the active slot. These names are what the mixins and their tests
    # have always used, so they stay, as views onto the active slot.
    document = property(lambda self: self.active_slot.document)
    image_panel = property(lambda self: self.active_slot.image_panel)
    _sector_panel = property(lambda self: self.active_slot.sector_panel)
    _right_tabs = property(lambda self: self.active_slot.tabs)
    _splitter = property(lambda self: self.active_slot.splitter)
    tag_tree = property(lambda self: self.active_slot.tag_tree)
    tags_panel = property(lambda self: self.active_slot.tags_panel)
    tags_rail = property(lambda self: self.active_slot.tags_rail)
    tags_dock = property(lambda self: self.active_slot.tags_dock)

    # The open file's state lives on the slot's document; these are views onto it.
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
        #: The settings, typed and checked (SRS-072): every read and write goes
        #: through it, and a stored layout from an older version is migrated.
        self.store = settings_store.SettingsStore(self.settings, self)
        # Resolved before anything is built, because what gets built depends on
        # it: with editing off the mutation commands are never created, so
        # there is nothing greyed-out for the user to ask about. Made the
        # session's mode here too, so that the mutation paths, which ask it for
        # themselves, get the answer these menus were built from.
        stored = self.store.stored(settings_store.EDITING)
        self._editing_mode = set_editing_mode(
            resolve_editing(session_environment(), stored))
        # Applied before anything is built, so no widget is ever drawn in the
        # platform's own colours first and then repainted.
        self._theme = themes.theme_named(self.store.get(settings_store.THEME))
        themes.apply_theme(QApplication.instance(), self._theme)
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
        self._restore_layout()
        self._restore_tools()
        self._restore_explorer()
        self._restore_bottom_panel()
        self._apply_viewing_settings()
        # What a setting changed by anyone -- the Settings window, a test --
        # does to the window.
        self.store.changed.connect(self._on_setting_changed)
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
        if not enabled and any(slot.document.modified for slot in self.slots):
            if not self._confirm_discard_everywhere(reload=True):
                self.editing_action.setChecked(True)
                return False

        self._editing_mode = set_editing_mode(
            EditingMode(enabled=enabled, source="menu"))
        self.store.set(settings_store.EDITING, enabled)
        self.editing_action.setChecked(enabled)
        for slot in self.slots:
            slot.set_editable(enabled)
        if enabled:
            self._add_save_actions()
            self._add_edit_menu()
        else:
            self._remove_save_actions()
            self._remove_edit_menu()
        self._show_mode()
        self._show_changes()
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
        self.store.set(settings_store.THEME, self._theme.id)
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
        if hasattr(self, "panel_toggle_action"):
            self.panel_toggle_action.setIcon(icon("panel-bottom", self._theme["fg"]))
        if hasattr(self, "tool_rail"):
            self.tool_rail.paint_icons()
        if hasattr(self, "tools_toggle_action"):
            self._show_tools_toggle()
        if hasattr(self, "explorer_toggle_action"):
            self.explorer_toggle_action.setIcon(icon("panel-explorer", self._theme["fg"]))
            self._paint_activity_icons()
        for count, action in getattr(self, "layout_actions", {}).items():
            action.setIcon(icon(LAYOUT_ICONS[count], self._theme["fg"]))
        if hasattr(self, "presets_button"):
            self.presets_button.setIcon(icon("layout-preset", self._theme["fg"]))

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

        # Switches the side panel: Explorer (step 16), and PACS (step 18)
        # adds its button with its panel.
        self.activity_rail = QWidget()
        self.activity_rail.setObjectName(themes.ACTIVITY_RAIL)
        self.activity_rail.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.activity_rail.setFixedWidth(themes.ACTIVITY_RAIL_WIDTH)
        rail = QVBoxLayout(self.activity_rail)
        rail.setContentsMargins(0, 4, 0, 4)
        rail.setSpacing(0)
        self.explorer_button = QToolButton()
        self.explorer_button.setObjectName(themes.ACTIVITY_BUTTON)
        self.explorer_button.setCheckable(True)
        self.explorer_button.setFixedSize(themes.ACTIVITY_RAIL_WIDTH, 44)
        self.explorer_button.setIconSize(QSize(22, 22))
        self.explorer_button.setToolTip("Explorer")
        self.explorer_button.setAccessibleName("Explorer")
        self.explorer_button.clicked.connect(self.set_explorer_shown)
        rail.addWidget(self.explorer_button)
        # The PACS page in place of the viewer (step 18); pressed again, back.
        self.pacs_button = QToolButton()
        self.pacs_button.setObjectName(themes.ACTIVITY_BUTTON)
        self.pacs_button.setCheckable(True)
        self.pacs_button.setFixedSize(themes.ACTIVITY_RAIL_WIDTH, 44)
        self.pacs_button.setIconSize(QSize(22, 22))
        self.pacs_button.setToolTip("PACS")
        self.pacs_button.setAccessibleName("PACS")
        # Reached by Tab, not focused by a click: no focus ring left behind.
        for button in (self.explorer_button, self.pacs_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.pacs_button.clicked.connect(self.set_pacs_shown)
        rail.addWidget(self.pacs_button)
        rail.addStretch(1)
        # Settings, at the rail's foot (D2).
        self._setup_settings_button(rail)
        body.addWidget(self.activity_rail)

        # The folder tree, closed at first (step 16).
        self.explorer = ExplorerPanel()
        self.explorer.file_requested.connect(self._open_from_folders)
        self.explorer.open_folder_requested.connect(self.choose_explorer_folder)
        self.explorer.hide()
        body.addWidget(self.explorer)

        # The viewer, or the PACS page in its place (step 18).
        self.viewer_page = QWidget()
        workspace = QVBoxLayout(self.viewer_page)
        workspace.setContentsMargins(0, 0, 0, 0)
        workspace.setSpacing(0)
        self.pacs_servers = ServerStore(self.settings)
        self.pacs_page = PacsPage()
        self.pacs_page.server_chosen.connect(self.choose_pacs_server)
        self.pacs_page.manage_requested.connect(self.manage_pacs_servers)
        self.pacs_page.test_requested.connect(self.test_pacs_server)
        self._init_pacs_search()
        self.workspace = QStackedWidget()
        self.workspace.addWidget(self.viewer_page)
        self.workspace.addWidget(self.pacs_page)
        body.addWidget(self.workspace, stretch=1)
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

        # The files on screen and every view of each (steps 10, 11 and 13),
        # with a border between them. The layout decides how many show and
        # where, and a hidden one keeps its file. Two are built at once, and
        # the third and fourth when a layout first shows them: every slot is
        # restyled with each change of theme, shown or not.
        self.slots: list[Slot] = [Slot(letter, self.editing_enabled)
                                  for letter in SLOT_LETTERS[:2]]
        self.slot_grid = SlotGrid(self.slots)
        self.active_slot = self.slots[0]
        self.slot_layout = 1
        for slot in self.slots:
            self._wire_slot(slot)
        self.active_slot.set_active(True)
        self.slot_grid.arrange(self.slot_layout)

        # The image tools beside the slots (step 14): one mouse tool for every
        # slot, and commands for the active slot's image.
        self.tool_rail = ToolRail()
        self.tool_rail.tool_chosen.connect(self._on_tool_chosen)
        self.tool_rail.command.connect(self._on_tool_command)
        # On the right at first; step 15 lets it dock on the left or hide.
        self._viewer_row = QHBoxLayout()
        self._viewer_row.setContentsMargins(0, 0, 0, 0)
        self._viewer_row.setSpacing(0)
        # The slots, with the bottom panel (D1) wherever it is placed.
        self._setup_bottom_panel()
        self._setup_differences()
        self._setup_changes()
        self._place_bottom_panel()
        self._viewer_row.addWidget(self.tool_rail)
        layout.addLayout(self._viewer_row, stretch=1)

        self.status_bar = QStatusBar()
        self.status_bar.setFixedHeight(themes.STATUS_BAR_HEIGHT)
        self.status_bar.setSizeGripEnabled(False)
        self.setStatusBar(self.status_bar)
        # Where the open file came from: a local file, or which PACS.
        self.source_label = plain_label()
        self.source_label.setAccessibleName("Source")
        self.status_bar.addWidget(self.source_label)
        # The path and size: what gives way when the bar is short of room,
        # cut in the middle, so the items at its right keep their width.
        self.status_label = ElidedLabel()
        self.status_bar.addWidget(self.status_label, 1)
        # The modality, read from the file, beside the file it belongs to.
        self.modality_label = plain_label()
        self.modality_label.setToolTip("Modality (0008,0060)")
        self.status_bar.addWidget(self.modality_label)
        # The series the strip is narrowed to, "Series 4" (D6).
        self.scope_label = plain_label()
        self.scope_label.setAccessibleName("Strip narrowed to")
        self.scope_label.hide()
        self.status_bar.addWidget(self.scope_label)

        # Both modes say which one they are, at the quiet end of the status bar:
        # a session that is silent about it is a session in which "why is there
        # no Save?" and "did I just change this file?" are both open questions.
        self.mode_label = QLabel()
        self._show_mode()
        self.notice_label = plain_label(INTENDED_USE_NOTICE)
        self.notice_label.hide()
        # The pixel under the pointer, left of the counts (D4).
        self.status_bar.addPermanentWidget(self._setup_probe_label())
        # The open file's error and warning counts, which open Problems (D1).
        self.status_bar.addPermanentWidget(self.problem_counts)
        self.status_bar.addPermanentWidget(self.notice_label)
        self.status_bar.addPermanentWidget(self.mode_label)

        for slot in self.slots:
            self._show_placeholder(slot.tag_tree)
        # The explorer's Studies view, and the strip narrowed by it (D6).
        self._setup_studies()

    def _wire_slot(self, slot: Slot):
        """Connect a slot's views to the window, which acts on what they ask.

        The window's handlers act on the active slot, so a slot asking for
        something is made active first: an edit in slot B is slot B's edit.
        """
        def in_slot(handler):
            def run(*args):
                self.activate_slot(slot)
                handler(*args)
            return run

        slot.document.edited.connect(in_slot(self._on_document_edited))
        # A wheel's edit is a step on the slot's history (D7), as a tag's is.
        self._wire_slot_history(slot)
        # Connected in either mode: a read-only tree does not emit, and
        # _on_edit_requested refuses for itself, so the mode can be switched
        # without rewiring.
        slot.tag_tree.edit_requested.connect(in_slot(self._on_edit_requested))
        slot.tag_tree.matches_changed.connect(
            lambda position, count: slot is self.active_slot
            and self._on_matches_changed(position, count))
        slot.tags_dock.state_changed.connect(
            lambda state: self._on_tags_state_changed(slot, state))
        slot.tags_dock.focus_leaving.connect(self.file_strip.focus_current)
        slot.header.clicked.connect(lambda: self.activate_slot(slot))
        # Its findings' counts: that slot, on Problems (D1).
        slot.header.problems_clicked.connect(self.show_problems)
        slot.tags_panel.restore_filter_requested.connect(self._restore_filter)
        # The pixel probe and the window presets (D4).
        self._wire_slot_viewing(slot)

    # ── Slots ─────────────────────────────────────────────────────────────────

    def set_slot_layout(self, count: int, remember: bool = True):
        """Show *count* slots, as :data:`LAYOUTS` lays out that many: the
        title bar's layout switcher. Each file stays in its slot.

        Not *remember*ed, the change lasts this session only: the next one
        opens in the layout the user last chose.
        """
        if count not in LAYOUTS:
            raise ValueError(f"not a slot layout: {count!r}")
        self.slot_layout = count
        self._build_slots(count)
        self.slot_grid.arrange(count)
        for slot in self.slots:
            # One slot needs no telling apart, and looks as it did before;
            # under a maximised bottom panel the headers are what is left.
            slot.show_header(count > 1 or self.bottom_panel.maximised)
        if self.slots.index(self.active_slot) >= count:
            self.activate_slot(self.slots[0])
        if self.bottom_panel.maximised:
            self._fit_folded_slots()        # more or fewer headers to leave room for
        self._show_slot_letters()
        self._refresh_differences()         # other slots on screen to compare
        self.explorer.studies.set_slot_letters(SLOT_LETTERS[:count])  # its menus (D6)
        # A click anywhere in a slot makes it active, not only on its header.
        # That takes watching every event in the application, so it is done
        # only while there is more than one slot to choose between.
        self._watch_clicks(count > 1)
        self.layout_actions[count].setChecked(True)
        if remember:
            self.store.set(settings_store.LAYOUT, count)

    def _build_slots(self, count: int):
        """Build the slots up to *count*, as the first two were built."""
        while len(self.slots) < count:
            slot = Slot(SLOT_LETTERS[len(self.slots)], self.editing_enabled)
            self.slots.append(slot)         # the grid's list too
            self.slot_grid.adopt(slot)
            self._wire_slot(slot)
            self._show_placeholder(slot.tag_tree)
            slot.tags_panel.filter_bar.hide()
            slot.body.setVisible(not self.slot_grid.folded)
            slot.image_panel.set_tool(self.tool_rail.tool)
            self._apply_viewing_settings([slot])
            self._restore_slot(slot)

    def _restore_layout(self):
        self.set_slot_layout(self.store.get(settings_store.LAYOUT)
                             if self.restores_session else settings_store.LAYOUT.default,
                             remember=self.restores_session)

    def activate_slot(self, slot: Slot, reveal: bool = True):
        """Make *slot* the one the strip loads into and the window describes.

        *reveal* scrolls a stacked column to it; not for a click on the slot,
        which the user can already see, and whose drag would move under them.
        """
        old = self.active_slot
        if slot is old:
            return
        old.set_active(False)
        self.active_slot = slot
        slot.set_active(True)
        if reveal:
            self.slot_grid.reveal(slot)
        self.pacs_page.set_active_letter(slot.letter)   # where its Open goes

        # The filter goes with the active slot, and stays in force in both.
        old.tags_panel.filter_bar.hide()
        for widget, stretch in self._filter_widgets:
            old.tags_panel.filter_row.removeWidget(widget)
            slot.tags_panel.filter_row.addWidget(widget, stretch=stretch)
        slot.tags_panel.filter_bar.show()
        self._move_filter_notice(old, slot)
        self._on_matches_changed(self.tag_tree.match_position, self.tag_tree.match_count)
        self.tags_toggle_action.setChecked(self.tags_dock.visible)

        # The window's own regions describe the active slot's file.
        self._show_title()
        self.header_strip.load_dataset(self._dataset)
        self._show_status()
        self._describe_findings()
        self._refresh_differences()         # another pair, or the same one
        self._show_history_actions()        # its own history (D7)
        self._show_changes()
        self._update_export_actions()
        self._show_applicable_tools()
        for action in (self.save_action, self.save_as_action):
            if action is not None:
                action.setEnabled(self._dataset is not None)
        if self.current_file:
            # A strip narrowed to a series stays so (D6), the file ringed if in it.
            self._scan_folder(self.current_file, keep_scope=True)
        else:
            # An empty slot keeps the strip as it is, to choose a file from.
            self._folder_index = -1
            self._update_nav_state()

    def _show_slot_letters(self):
        """Badge each preview in the strip with the slots showing its file.

        Only while there is more than one slot to tell apart, as with the
        slot headers, and only for slots on screen.
        """
        letters: dict[str, tuple[str, ...]] = {}
        # A retrieved study's strip has a preview for each series: a slot's
        # badge goes on its series' first file.
        first_of = getattr(self, "_strip_first_of", {})
        if self.slot_layout > 1:
            for slot in self.slots[:self.slot_layout]:
                if slot.document.path:
                    path = first_of.get(slot.document.path, slot.document.path)
                    letters[path] = letters.get(path, ()) + (slot.letter,)
        self.file_strip.set_slot_letters(letters)

    def slot_of(self, widget) -> Slot | None:
        """The slot *widget* is in, if it is in one."""
        while widget is not None:
            if isinstance(widget, Slot) and widget in self.slots:
                return widget
            widget = widget.parentWidget()
        return None

    def showEvent(self, event):
        # Closed and opened again (from the Dock, on macOS), the window
        # watches for slot clicks again as closing stopped it doing.
        self._watch_clicks(self.slot_layout > 1)
        super().showEvent(event)

    def _watch_clicks(self, on: bool):
        app = QApplication.instance()
        if on:
            app.installEventFilter(self)    # installing twice still calls once
        else:
            app.removeEventFilter(self)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.MouseButtonPress and self.slot_layout > 1
                and isinstance(watched, QWidget) and watched.window() is self):
            slot = self.slot_of(watched)
            if slot is not None:
                self.activate_slot(slot, reveal=False)
        return False

    # ── Tools ─────────────────────────────────────────────────────────────────

    # ── The tool rail's place (step 15) ──────────────────────────────────────

    @property
    def tools_side(self) -> str:
        return self.tool_rail.side

    @property
    def tools_shown(self) -> bool:
        return not self.tool_rail.isHidden()

    def set_tools_side(self, side: str, remember: bool = True):
        """Dock the tool rail on *side* of the slots, LEFT or RIGHT."""
        if side not in TOOLS_SIDES:
            raise ValueError(f"not a side: {side!r}")
        self._viewer_row.removeWidget(self.tool_rail)
        self._viewer_row.insertWidget(0 if side == LEFT else 1, self.tool_rail)
        self.tool_rail.set_side(side)
        self.tools_side_actions[side].setChecked(True)
        self._show_tools_toggle()
        if remember:
            self.store.set(settings_store.TOOLS_SIDE, side)

    def set_tools_shown(self, shown: bool, remember: bool = True):
        """Show or hide the tool rail. Hidden, the mouse tool stays in force."""
        self.tool_rail.setVisible(bool(shown))
        self.tools_toggle_action.setChecked(bool(shown))
        if remember:
            self.store.set(settings_store.TOOLS_SHOWN, bool(shown))

    def _show_tools_toggle(self):
        """The toggle's icon draws the rail on the side it docks on."""
        name = "panel-tools-left" if self.tool_rail.side == LEFT else "panel-tools"
        self.tools_toggle_action.setIcon(icon(name, self._theme["fg"]))

    def _restore_tools(self):
        self.set_tools_side(self.store.get(settings_store.TOOLS_SIDE), remember=False)
        self.set_tools_shown(self.store.get(settings_store.TOOLS_SHOWN), remember=False)

    # ── The explorer (step 16) ───────────────────────────────────────────────

    @property
    def explorer_shown(self) -> bool:
        return not self.explorer.isHidden()

    def set_explorer_shown(self, shown: bool, remember: bool = True):
        """Open or close the explorer, from the activity rail or the title bar.

        Opened from the PACS page, it goes back to the viewer with it.
        """
        shown = bool(shown)
        if shown and getattr(self, "workspace", None) is not None and self.pacs_shown:
            self.set_pacs_shown(False)
        self.explorer.setVisible(shown)
        self.explorer_button.setChecked(shown)
        self.explorer_toggle_action.setChecked(shown)
        if shown:
            self._show_in_explorer()
        if remember:
            self.store.set(settings_store.EXPLORER_SHOWN, shown)

    def choose_explorer_folder(self):
        """Ask for the folder to explore: the one the user gives access to."""
        start = self.explorer.root or (
            os.path.dirname(self.current_file) if self.current_file else "")
        folder = QFileDialog.getExistingDirectory(self, "Open Folder", start)
        if folder:
            self.explorer.set_root(folder)
            self.store.set(settings_store.EXPLORER_ROOT, self.explorer.root)

    def _show_in_explorer(self):
        """Highlight the active slot's file; only while the explorer is open."""
        if hasattr(self, "explorer") and self.explorer_shown:
            self.explorer.show_file(self.active_slot.document.path)

    def _paint_activity_icons(self):
        """The rail's icons: rail-fg, and rail-fg-on for the open panel."""
        drawn = icon("files", self._theme["rail-fg"], 22)
        on = icon("files", self._theme["rail-fg-on"], 22)
        for size in on.availableSizes():
            for mode in (drawn.Mode.Normal, drawn.Mode.Active):
                drawn.addPixmap(on.pixmap(size), mode, drawn.State.On)
        self.explorer_button.setIcon(drawn)
        drawn = icon("db", self._theme["rail-fg"], 22)
        on = icon("db", self._theme["rail-fg-on"], 22)
        for size in on.availableSizes():
            for mode in (drawn.Mode.Normal, drawn.Mode.Active):
                drawn.addPixmap(on.pixmap(size), mode, drawn.State.On)
        self.pacs_button.setIcon(drawn)
        self.settings_button.setIcon(icon("gear", self._theme["rail-fg"], 22))

    def _restore_explorer(self):
        root = self.store.get(settings_store.EXPLORER_ROOT)
        if root and os.path.isdir(root):
            self.explorer.set_root(root)
        self._restore_explorer_view()
        self.set_explorer_shown(
            self.store.get(settings_store.EXPLORER_SHOWN), remember=False)

    def _on_tool_chosen(self, tool: str):
        """One mouse tool for every slot: what a drag on any image does."""
        for slot in self.slots:
            slot.image_panel.set_tool(tool)

    def _show_applicable_tools(self):
        """Offer on the tool rail only what applies to the active slot's file
        (step 24): window/level to a greyscale image, not to a colour one, a
        photo or a PDF; scroll to more than one frame or page."""
        panel = self.image_panel
        frames = panel.frame_count()
        self.tool_rail.set_applicable(WINDOW, not frames or panel.windowable)
        self.tool_rail.set_applicable(SCROLL, not frames or frames > 1)
        self.tool_rail.keep_usable()

    def _on_tool_command(self, command: str):
        """Rotate, flip, invert or reset the active slot's image."""
        panel = self.image_panel
        {"rotate": panel.rotate, "flip": panel.flip, "invert": panel.invert,
         "reset": panel.reset_view}[command]()

    def _confirm_discard_everywhere(self, reload: bool = False) -> bool:
        """Ask about the unsaved edits in each slot. False if any is cancelled.

        Each slot with edits is shown and made active while it is asked about,
        so the question is about a file the user can see. Once all are
        answered the layout is put back as it was: showing a slot to ask
        about it is not the user choosing a layout. Cancelled, the slot asked
        about stays shown, and that layout is the one remembered.
        """
        active, layout = self.active_slot, self.slot_layout
        for slot in self.slots:
            if not slot.document.modified:
                continue
            if not slot.isVisible():
                # The smallest layout that shows it.
                index = self.slots.index(slot)
                self.set_slot_layout(min(c for c in LAYOUTS if c > index),
                                     remember=False)
            self.activate_slot(slot)
            confirmed = (self._confirm_discard_if_modified(reload=True) if reload
                         else self._confirm_discard_if_modified())
            if not confirmed:
                self.store.set(settings_store.LAYOUT, self.slot_layout)
                return False
        if self.slot_layout != layout:
            self.set_slot_layout(layout)
        if active.isVisible():
            self.activate_slot(active)
        return True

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

    def _show_placeholder(self, tree=None):
        tree = tree or self.tag_tree
        tree.clear()
        placeholder = QTreeWidgetItem(["Open a DICOM file to view its tags", "", "", ""])
        placeholder.setForeground(0, tree.palette().mid())
        tree.invisibleRootItem().addChild(placeholder)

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

        # Every setting, by category (D2). On macOS the role moves it to the
        # application menu, where that platform keeps Settings.
        file_menu.addSeparator()
        self.settings_action = QAction("Se&ttings…", self)
        self.settings_action.setShortcut("Ctrl+,")
        self.settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        self.settings_action.triggered.connect(self.show_settings)
        file_menu.addAction(self.settings_action)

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
        self._view_menu = view_menu

        # The filter field is the search box; this is the shortcut that reaches
        # it, so the core inspector gesture does not require the mouse.
        find_action = QAction("&Find Tag or Value…", self)
        find_action.setShortcut(QKeySequence.StandardKey.Find)
        find_action.triggered.connect(self._focus_filter)
        view_menu.addAction(find_action)

        view_menu.addSeparator()

        expand_all = QAction("Expand All", self)
        expand_all.setShortcut("Ctrl+Right")
        expand_all.triggered.connect(lambda: self.tag_tree.expandAll())
        view_menu.addAction(expand_all)

        collapse_all = QAction("Collapse All", self)
        collapse_all.setShortcut("Ctrl+Left")
        collapse_all.triggered.connect(lambda: self.tag_tree.collapseAll())
        view_menu.addAction(collapse_all)

        view_menu.addSeparator()
        # The active slot's image: fitted, as a file opens, or one image pixel
        # to one screen point (SRS-071). The shortcuts are the image editors'.
        self.fit_action = QAction("F&it to Window", self)
        self.fit_action.setShortcut("Ctrl+0")
        self.fit_action.triggered.connect(lambda: self.image_panel.fit_to_window())
        view_menu.addAction(self.fit_action)
        self.actual_size_action = QAction("&Actual Size", self)
        self.actual_size_action.setShortcut("Ctrl+1")
        self.actual_size_action.setToolTip("One image pixel to one screen point")
        self.actual_size_action.triggered.connect(
            lambda: self.image_panel.show_actual_size())
        view_menu.addAction(self.actual_size_action)
        # The pixel probe and the active slot's window presets (D4).
        self._setup_viewing_menu(view_menu)

        view_menu.addSeparator()
        # The title bar's toggles, also here for anyone who looks for them.
        self.explorer_toggle_action = QAction("&Explorer", self)
        self.explorer_toggle_action.setCheckable(True)
        self.explorer_toggle_action.setShortcut("Ctrl+Shift+E")
        self.explorer_toggle_action.setToolTip("Hide or show the explorer")
        self.explorer_toggle_action.triggered.connect(self.set_explorer_shown)
        view_menu.addAction(self.explorer_toggle_action)
        self._setup_explorer_view_menu(view_menu)
        self.tags_toggle_action = QAction("&Tags Panel", self)
        self.tags_toggle_action.setCheckable(True)
        self.tags_toggle_action.setChecked(True)
        self.tags_toggle_action.setToolTip("Hide or show the tags")
        self.tags_toggle_action.triggered.connect(lambda _checked: self.tags_dock.toggle())
        view_menu.addAction(self.tags_toggle_action)
        # The bottom panel (D1): Problems, for the active slot's file.
        self.panel_toggle_action = QAction("&Panel", self)
        self.panel_toggle_action.setCheckable(True)
        self.panel_toggle_action.setShortcut("Ctrl+J")
        self.panel_toggle_action.setToolTip(
            "Hide or show the panel" + key_hint("Ctrl+J"))
        self.panel_toggle_action.triggered.connect(self.set_bottom_panel_shown)
        view_menu.addAction(self.panel_toggle_action)
        # The panel's Differences tab, comparing two slots' tags (D5).
        self._setup_compare_action(view_menu)

        # The title bar's other toggle, and which side the rail docks on.
        self.tools_toggle_action = QAction("T&ool Rail", self)
        self.tools_toggle_action.setCheckable(True)
        self.tools_toggle_action.setChecked(True)
        self.tools_toggle_action.setToolTip("Hide or show the tools")
        self.tools_toggle_action.triggered.connect(self.set_tools_shown)
        view_menu.addAction(self.tools_toggle_action)
        side_menu = view_menu.addMenu("Tool Rail &Side")
        side_group = QActionGroup(self)
        side_group.setExclusive(True)
        self.tools_side_actions: dict[str, QAction] = {}
        for side in TOOLS_SIDES:
            action = QAction(TOOLS_SIDE_NAMES[side], self)
            action.setCheckable(True)
            action.setChecked(side == RIGHT)
            action.triggered.connect(lambda _checked, side=side: self.set_tools_side(side))
            side_group.addAction(action)
            side_menu.addAction(action)
            self.tools_side_actions[side] = action

        # How many files side by side; also the title bar's switcher.
        layout_menu = view_menu.addMenu("&Layout")
        layout_group = QActionGroup(self)
        layout_group.setExclusive(True)
        self.layout_actions: dict[int, QAction] = {}
        for count in LAYOUTS:
            name = LAYOUT_NAMES[count]
            action = QAction(name, self)
            action.setCheckable(True)
            action.setToolTip(name.replace("&", ""))
            action.triggered.connect(
                lambda _checked, count=count: self.set_slot_layout(count))
            layout_group.addAction(action)
            layout_menu.addAction(action)
            self.layout_actions[count] = action
        # Presets (step 23): a layout and each slot's scan type, by name.
        layout_menu.addSeparator()
        self.save_preset_action = QAction("Save Layout as &Preset…", self)
        self.save_preset_action.triggered.connect(lambda: self.save_layout_preset())
        layout_menu.addAction(self.save_preset_action)
        self.apply_preset_menu = layout_menu.addMenu("&Apply Preset")
        self.apply_preset_menu.aboutToShow.connect(
            lambda: self._fill_apply_menu(self.apply_preset_menu))
        self.delete_preset_menu = layout_menu.addMenu("&Delete Preset")
        self.delete_preset_menu.aboutToShow.connect(
            lambda: self._fill_delete_menu(self.delete_preset_menu))
        self._fill_delete_menu(self.delete_preset_menu)     # enabled only with one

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

        # Save, and the Edit menu between File and View (D7): editing only.
        if self.editing_enabled:
            self._add_save_actions()
            self._add_edit_menu()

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
        validation = self.document.validation
        ProblemsDialog(self, dataset_context=self._dataset_context,
                       validation=validation.report_lines() if validation else None,
                       ).exec()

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
        prev_button = self._match_button(self.prev_match_action)
        filter_row.addWidget(prev_button)

        self.match_label = QLabel("")
        self.match_label.setObjectName(themes.MUTED_TEXT)
        # As wide as its longest text, so the field beside it does not shift
        # as the count changes while typing.
        metrics = self.match_label.fontMetrics()
        self.match_label.setFixedWidth(8 + max(
            metrics.horizontalAdvance(text) for text in ("999 matches", "999 / 999")))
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
        next_button = self._match_button(self.next_match_action)
        filter_row.addWidget(next_button)
        # What moves to the active slot's panel, with its stretch there.
        self._filter_widgets = [
            (self.filter_box, 1), (prev_button, 0), (self.match_label, 0),
            (next_button, 0)]
        for slot in self.slots:
            slot.tags_panel.filter_bar.setVisible(slot is self.active_slot)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        # How many files side by side (steps 11 and 13): one button each, the
        # one in force pressed.
        for action in self.layout_actions.values():
            toolbar.addAction(action)
        # The presets beside the layouts they keep (step 23).
        self.presets_menu = QMenu(self)
        self.presets_menu.aboutToShow.connect(lambda: self._fill_presets_menu(self.presets_menu))
        self.presets_button = QToolButton()
        self.presets_button.setToolTip("Layout presets")
        self.presets_button.setAccessibleName("Layout presets")
        self.presets_button.setMenu(self.presets_menu)
        self.presets_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.presets_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        toolbar.addWidget(self.presets_button)
        # And on the PACS page, for the study selected there.
        self.pacs_preset_menu = QMenu(self)
        self.pacs_preset_menu.aboutToShow.connect(
            lambda: self._fill_apply_menu(self.pacs_preset_menu))
        self.pacs_page.preset_button.setMenu(self.pacs_preset_menu)
        toolbar.addSeparator()

        # Hides or shows the tags (step 8), beside the theme toggle as the
        # design's title bar has its panel toggles.
        toolbar.addAction(self.explorer_toggle_action)
        toolbar.addAction(self.tags_toggle_action)
        toolbar.addAction(self.panel_toggle_action)
        toolbar.addAction(self.tools_toggle_action)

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
        if not self._clearing_filter:
            self._forget_cleared_filter()      # edited: the notice has had its say
        rows = sum(slot.tag_tree.row_count for slot in self.slots)
        if text.strip() and rows >= FILTER_DEBOUNCE_ROWS:
            self._filter_timer.start()
        else:
            self._filter_timer.stop()
            self._filter_slots(text)

    def _apply_filter(self):
        """Run a filter that is still waiting for a pause in typing."""
        self._filter_timer.stop()
        self._filter_slots(self.filter_box.text())

    def _filter_slots(self, text: str):
        """Filter every slot's tags, so one tag can be followed across files."""
        for slot in self.slots:
            slot.tag_tree.filter(text)
            if slot is not self.active_slot:
                slot.tags_panel.show_no_match(
                    bool(text.strip()) and slot.tag_tree.match_count == 0)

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

    def _on_tags_state_changed(self, slot: Slot, state: str):
        """Keep the toggle in step with the panel, and remember the state.

        Each slot keeps its own (step 11): one compared file's tags can be
        folded away while the other's stay open.
        """
        if slot is self.active_slot:
            self.tags_toggle_action.setChecked(state != HIDDEN)
        self.store.set(settings_store.TAGS_STATE.for_slot(slot.letter), state)
        self.store.set(settings_store.TAGS_SHOWN.for_slot(slot.letter),
                       slot.tags_dock.shown_state)
        self._save_tags_width(slot)

    def _save_tags_width(self, slot: Slot | None = None):
        for slot in [slot] if slot is not None else self.slots:
            if slot.tags_dock.panel_width >= TAGS_PANEL_MIN_WIDTH:
                self.store.set(settings_store.TAGS_WIDTH.for_slot(slot.letter),
                               slot.tags_dock.panel_width)

    def _restore_tags_state(self, slot: Slot):
        state = self.store.get(settings_store.TAGS_STATE.for_slot(slot.letter))
        if state is not None:
            slot.tags_dock.restore(
                state, self.store.get(settings_store.TAGS_SHOWN.for_slot(slot.letter)),
                self.store.get(settings_store.TAGS_WIDTH.for_slot(slot.letter)))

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
