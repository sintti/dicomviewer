"""The Settings window's contents, and what each setting does (D2, SRS-075).

The window (:mod:`dicomviewer.ui.settings_dialog`) shows rows; this module
says which rows there are, by category, and what reading and changing each
one does. Most write the settings store (SRS-072) and the window reacts to
the store's ``changed`` signal; the theme, the tool rail side and editing go
through the window's own methods, as the title bar and menus do, so that
every way of changing them does the same thing.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QToolButton

from dicomviewer import diagnostics
from dicomviewer.app import settings_store as ss
from dicomviewer.editing import EDITING_ENV, session_environment
from dicomviewer.ui import theme as themes
from dicomviewer.ui.settings_dialog import (
    BUTTON, CHECK, RADIO, SPIN, Category, Row, SettingsDialog,
)


class SettingsMixin:
    """Opens the Settings window and applies what it changes."""

    _settings_dialog: SettingsDialog | None = None

    def _setup_settings_button(self, rail_layout):
        """The gear at the foot of the activity rail."""
        self.settings_button = QToolButton()
        self.settings_button.setObjectName(themes.ACTIVITY_BUTTON)
        self.settings_button.setFixedSize(themes.ACTIVITY_RAIL_WIDTH, 44)
        self.settings_button.setIconSize(QSize(22, 22))
        self.settings_button.setToolTip("Settings")
        self.settings_button.setAccessibleName("Settings")
        self.settings_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.settings_button.clicked.connect(self.show_settings)
        rail_layout.addWidget(self.settings_button)

    def show_settings(self):
        """Open the Settings window, or raise it if it is open."""
        if self._settings_dialog is None:
            self._settings_dialog = SettingsDialog(self._settings_categories(), self)
            self.store.changed.connect(self._settings_dialog_follow)
            self._settings_dialog.finished.connect(lambda _r: None)
        self._settings_dialog.open_at_search()
        return self._settings_dialog

    def _settings_dialog_follow(self, _key, _value):
        if self._settings_dialog is not None:
            self._settings_dialog.refresh()

    # ── What a change does ────────────────────────────────────────────────────

    def _on_setting_changed(self, key: str, value):
        """React to a setting written by anyone: the dialog, a menu, a test."""
        if key == ss.RECENT_LIMIT.key:
            self._update_recent_menu()
        elif key in (ss.INITIAL_WINDOW.key, ss.OPEN_SIZE.key):
            self._apply_viewing_settings()
        elif key == ss.PIXEL_PROBE.key:
            self._apply_probe_setting()
        elif key in (ss.WINDOW_PRESETS.key, ss.BUILT_IN_PRESETS.key):
            self._apply_window_presets()
        elif key == ss.DIFF_IGNORE.key:
            self._refresh_differences()
        elif key == ss.LOG_DETAIL.key:
            diagnostics.set_log_preferences(detailed=value == ss.LOG_DETAILED)
        elif key == ss.LOG_PATHS.key:
            diagnostics.set_log_preferences(paths=bool(value))
        elif key == ss.PACS_SESSION_MINUTES.key and self._pacs_idle.isActive():
            self._pacs_idle.start(int(value) * 60_000)

    def _apply_viewing_settings(self, slots=None):
        """What each slot's image opens with, from the next image on."""
        full = self.store.get(ss.INITIAL_WINDOW) == ss.WINDOW_FULL_RANGE
        actual = self.store.get(ss.OPEN_SIZE) == ss.SIZE_ACTUAL
        for slot in slots or self.slots:
            slot.image_panel.full_range_on_open = full
            slot.image_panel.actual_size_on_open = actual
        self._apply_probe_setting(slots)
        self._apply_window_presets(slots)

    # ── The rows ──────────────────────────────────────────────────────────────

    def _stored(self, setting):
        return (lambda: self.store.get(setting),
                lambda value: self.store.set(setting, value))

    def _settings_categories(self) -> list[Category]:
        theme_names = [(t.id, t.name) for t in themes.THEMES.values()]

        def row(key, setting, label, description, control, **more):
            get, put = self._stored(setting)
            more.setdefault("get", get)
            more.setdefault("set", put)
            return Row(key, label, description, control, default=setting.default, **more)

        general = Category("General", [
            row("recent_limit", ss.RECENT_LIMIT, "Recent files to keep",
                "How many files File › Open Recent lists.", SPIN,
                minimum=ss.RECENT_LIMIT.minimum, maximum=ss.RECENT_LIMIT.maximum,
                unit="files"),
            Row("clear_recent", "Clear recent files",
                "Empty File › Open Recent now.", BUTTON, action=self._clear_recent),
            row("restore_session", ss.RESTORE_SESSION,
                "Restore window and slot layout on start",
                "Open where the window was, with the slots as they were.", CHECK),
        ])
        appearance = Category("Appearance", [
            row("theme", ss.THEME, "Theme", "The colours of the whole application.",
                RADIO, choices=tuple(theme_names), set=self.set_theme),
            row("tools_side", ss.TOOLS_SIDE, "Tool rail side",
                "Which side of the slots the image tools stand.", RADIO,
                choices=((ss.LEFT, "Left"), (ss.RIGHT, "Right")),
                set=self.set_tools_side),
        ])
        viewing = Category("Viewing", [
            row("initial_window", ss.INITIAL_WINDOW, "Initial window",
                "The window an image opens with: the one the file gives, or "
                "every value from black to white.", RADIO,
                choices=((ss.WINDOW_FROM_FILE, "From the file"),
                         (ss.WINDOW_FULL_RANGE, "Full pixel range"))),
            row("open_size", ss.OPEN_SIZE, "Image size on open",
                "Fitted to the slot, or one image pixel to one screen point.", RADIO,
                choices=((ss.SIZE_FIT, "Fit to slot"), (ss.SIZE_ACTUAL, "Actual size, 1:1"))),
            row("pixel_probe", ss.PIXEL_PROBE, "Pixel probe",
                "Show the pixel under the pointer in the status bar: where it "
                "is, its stored value and the grey it is shown in. The same "
                "choice as View › Pixel Probe; it applies at once.", CHECK),
            Row("window_presets", "Window presets…",
                "Add, change, reorder or remove your window presets, and hide "
                "the built-in CT ones.", BUTTON, action=self.manage_window_presets),
            Row("diff_ignore", "Tag comparison ignore list…",
                "What the panel's Differences tab leaves out when it compares "
                "two files: UIDs, dates and times and file meta at first.", BUTTON,
                action=self.edit_diff_ignore),
        ], scope="Applies to images you open from now on")
        editing = Category("Editing", [
            row("editing", ss.EDITING, "Allow editing",
                "The same choice as File › Enable Editing: whether this "
                "application may change the files it opens.", CHECK,
                set=lambda on: self.set_editing_enabled(bool(on)),
                locked_by=lambda: EDITING_ENV if str(session_environment() or "").strip()
                else None),
        ])
        pacs = Category("PACS", [
            row("pacs_minutes", ss.PACS_SESSION_MINUTES, "Session timeout",
                "A PACS session ends after this long without activity, and its "
                "results and retrieved images go with it.", SPIN,
                minimum=ss.PACS_SESSION_MINUTES.minimum,
                maximum=ss.PACS_SESSION_MINUTES.maximum, unit="minutes"),
            Row("pacs_servers", "Manage servers…",
                "Add, change or remove the PACS servers.", BUTTON,
                action=self.manage_pacs_servers),
        ])
        diagnostics_rows = Category("Diagnostics", [
            row("log_detail", ss.LOG_DETAIL, "Log detail",
                "Detailed adds the debugging lines a bug report may need.", RADIO,
                choices=((ss.LOG_NORMAL, "Normal"), (ss.LOG_DETAILED, "Detailed")),
                locked_by=lambda: diagnostics.LOG_LEVEL_ENV
                if diagnostics.environment_decides(diagnostics.LOG_LEVEL_ENV) else None),
            row("log_paths", ss.LOG_PATHS, "Include file paths in the log",
                "Off, each path is a code that names no patient: on, a log "
                "sent to anyone shows where your files are, and their names.", CHECK,
                locked_by=lambda: diagnostics.LOG_PATHS_ENV
                if diagnostics.environment_decides(diagnostics.LOG_PATHS_ENV) else None),
            Row("log_folder", "Open log folder",
                "Where this application keeps its log files.", BUTTON,
                action=self._open_log_folder),
        ])
        return [general, appearance, viewing, editing, pacs, diagnostics_rows]

    def _open_log_folder(self):
        state = diagnostics.current_state()
        folder = (state.log_path.parent if state is not None and state.log_path is not None
                  else diagnostics.log_directory())
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
