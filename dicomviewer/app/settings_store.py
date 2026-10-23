"""The application's settings: one catalogue, one typed store over QSettings.

Every setting the application keeps is a :class:`Setting` in :data:`CATALOGUE`,
with its key, its type, its default and the values it may take. The
:class:`SettingsStore` reads and writes them through the window's
``QSettings``, so that

- a value comes back in its type whichever backend stored it: an INI file, a
  macOS property list and the Windows registry each give a bool or a number
  back differently;
- a value that is absent, of the wrong type or not one of those the setting
  takes reads as the default, as if it had never been stored;
- a change is announced (:attr:`SettingsStore.changed`), for the settings
  dialog (D2) and anything else that shows a setting;
- a stored layout from an older version is migrated, once, when the store is
  opened (:func:`migrate`).

The keys are the ones the application has always used, so that nobody's
stored choices are lost; :data:`CATALOGUE` is where a new one is added, never
a bare string at the call site. A key that a module below the application
layer already names (the theme, the tags panel, the presets, the PACS
servers) is taken from that module, so it is spelled once. Settings are per user: ``QSettings``' user
scope, the user's own preferences file, registry hive or INI file.

The store holds nothing itself: each read goes to ``QSettings``, so a value
written there by other code (or by a test) is what the next read returns.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import QByteArray, QObject, Signal

from dicomviewer.core.presets import PRESETS_SETTING
from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.servers import CURRENT_SETTING, SERVERS_SETTING
from dicomviewer.ui import theme as themes
from dicomviewer.ui.bottom_panel import DEFAULT_HEIGHT as PANEL_DEFAULT_HEIGHT
from dicomviewer.ui.bottom_panel import MIN_HEIGHT as PANEL_MIN_HEIGHT
from dicomviewer.ui.explorer import FOLDERS as EXPLORER_FOLDERS
from dicomviewer.ui.explorer import VIEWS as EXPLORER_VIEWS
from dicomviewer.ui.pacs import (
    SESSION_MINUTES_DEFAULT, SESSION_MINUTES_MAX, SESSION_MINUTES_MIN,
)
from dicomviewer.ui.tags_panel import (
    OPEN, RAIL, STATES, TAGS_SHOWN_SETTING, TAGS_STATE_SETTING, TAGS_WIDTH_SETTING,
)

log = get_logger(__name__)

#: The layouts the switcher offers, by how many slots each shows, in the
#: switcher's order (redesign steps 11 and 13): one, two, a 2 by 2 grid, and
#: one large beside two small.
LAYOUTS = (1, 2, 4, 3)
#: The bottom panel's tabs, by key; each later design adds its own (D1).
PROBLEMS_TAB = "problems"
DIFFERENCES_TAB = "differences"
CHANGES_TAB = "changes"
PANEL_TABS = (PROBLEMS_TAB, DIFFERENCES_TAB, CHANGES_TAB)
#: What an image opens with: the window the file gives, or its full range;
#: fitted to the slot, or at actual size (SRS-071).
WINDOW_FROM_FILE, WINDOW_FULL_RANGE = "file", "full"
INITIAL_WINDOWS = (WINDOW_FROM_FILE, WINDOW_FULL_RANGE)
SIZE_FIT, SIZE_ACTUAL = "fit", "actual"
OPEN_SIZES = (SIZE_FIT, SIZE_ACTUAL)
#: How much the log says.
LOG_NORMAL, LOG_DETAILED = "normal", "detailed"
LOG_DETAILS = (LOG_NORMAL, LOG_DETAILED)
#: Which side of the slots the tool rail docks on.
LEFT, RIGHT = "left", "right"
TOOLS_SIDES = (LEFT, RIGHT)

#: The slot whose settings keep the keys they had before there were slots.
FIRST_SLOT = "A"

BOOL, INT, STR, LIST, BYTES = "bool", "int", "str", "list", "bytes"


@dataclass(frozen=True)
class Setting:
    """One setting: where it is kept, what type it is, and what it may be.

    *choices* limits it to those values; *minimum* and *maximum* clamp a
    number into its range (a stored number outside it is brought into it,
    not discarded). A *per_slot* setting is kept once for each slot, under
    :meth:`for_slot`'s key.
    """

    key: str
    kind: str
    default: object = None
    choices: tuple | None = None
    minimum: int | None = None
    maximum: int | None = None
    per_slot: bool = False
    #: What the setting is, for the settings dialog and the diagnostics.
    label: str = ""

    def for_slot(self, letter: str) -> "Setting":
        """The setting as slot *letter* keeps it: slot A under the plain key,
        as it was kept before there were slots, the others with their letter."""
        if not self.per_slot:
            raise ValueError(f"{self.key} is not kept per slot")
        key = self.key if letter == FIRST_SLOT else f"{self.key}_{letter}"
        return replace(self, key=key, per_slot=False)


# ── The catalogue ────────────────────────────────────────────────────────────

#: The schema version this build writes. Raise it with a step in MIGRATIONS.
SCHEMA_VERSION = 1
VERSION = Setting("settings/version", INT, 0, label="Settings layout version")

# Editing and appearance
EDITING = Setting("editing_enabled", BOOL, False,
                  label="Allow editing (File > Enable Editing)")
THEME = Setting(themes.THEME_SETTING, STR, themes.DEFAULT_THEME, choices=tuple(themes.THEMES),
                label="Theme")
# The window and its panels
GEOMETRY = Setting("geometry", BYTES, label="Window size and place")
LAYOUT = Setting("slot_layout", INT, 1, choices=LAYOUTS, label="Slot layout")
TOOLS_SIDE = Setting("tools_side", STR, RIGHT, choices=TOOLS_SIDES,
                     label="Tool rail side")
TOOLS_SHOWN = Setting("tools_shown", BOOL, True, label="Tool rail shown")
EXPLORER_ROOT = Setting("explorer_root", STR, "", label="Explorer folder")
EXPLORER_SHOWN = Setting("explorer_shown", BOOL, False, label="Explorer shown")
EXPLORER_VIEW = Setting("explorer_view", STR, EXPLORER_FOLDERS, choices=EXPLORER_VIEWS,
                        label="Explorer: folders or studies")
LAYOUT_PRESETS = Setting(PRESETS_SETTING, STR, "",
                         label="Layout presets (JSON)")
# Each slot's own
SPLITTER = Setting("splitter_state_tags_right", BYTES, per_slot=True,
                   label="Image and tags split")
TAGS_STATE = Setting(TAGS_STATE_SETTING, STR, None, choices=STATES, per_slot=True,
                     label="Tags panel: open, rail or hidden")
TAGS_SHOWN = Setting(TAGS_SHOWN_SETTING, STR, None, choices=(OPEN, RAIL), per_slot=True,
                     label="Tags panel: what the toggle brings back")
TAGS_WIDTH = Setting(TAGS_WIDTH_SETTING, INT, None, minimum=0, per_slot=True,
                     label="Tags panel width")
# The bottom panel (D1): hidden at first; its height, tab, and the Problems
# tab's severity toggles. Not part of a layout preset.
PANEL_SHOWN = Setting("bottom_panel/shown", BOOL, False, label="Bottom panel shown")
PANEL_HEIGHT = Setting("bottom_panel/height", INT, PANEL_DEFAULT_HEIGHT,
                       minimum=PANEL_MIN_HEIGHT, maximum=4000, label="Bottom panel height")
PANEL_TAB = Setting("bottom_panel/tab", STR, PROBLEMS_TAB, choices=PANEL_TABS,
                    label="Bottom panel tab")
PROBLEMS_ERRORS = Setting("bottom_panel/problems_errors", BOOL, True,
                          label="Problems: show errors")
PROBLEMS_WARNINGS = Setting("bottom_panel/problems_warnings", BOOL, True,
                            label="Problems: show warnings")
# Files
RECENT_FILES = Setting("recent_files", LIST, (), label="Recent files")
RECENT_LIMIT = Setting("recent_files_limit", INT, 10, minimum=0, maximum=20,
                       label="Recent files to keep")
RESTORE_SESSION = Setting("restore_session", BOOL, True,
                          label="Restore window and slot layout on start")
# Viewing: what an image opens with (the settings dialog, D2)
INITIAL_WINDOW = Setting("viewing/initial_window", STR, WINDOW_FROM_FILE,
                         choices=INITIAL_WINDOWS, label="Initial window")
OPEN_SIZE = Setting("viewing/open_size", STR, SIZE_FIT, choices=OPEN_SIZES,
                    label="Image size on open")
# The pixel probe and window presets (D4, SRS-077)
PIXEL_PROBE = Setting("viewing/pixel_probe", BOOL, True, label="Pixel probe")
WINDOW_PRESETS = Setting("viewing/window_presets", STR, "",
                         label="Window presets (JSON)")
BUILT_IN_PRESETS = Setting("viewing/built_in_presets", BOOL, True,
                           label="Show built-in CT presets")
# The tag comparison's ignore list (D5, SRS-078)
DIFF_IGNORE = Setting("viewing/diff_ignore", STR, "",
                      label="Tag comparison: ignore list (JSON)")
# PACS
PACS_SESSION_MINUTES = Setting(
    "pacs/session_minutes", INT, SESSION_MINUTES_DEFAULT,
    minimum=SESSION_MINUTES_MIN, maximum=SESSION_MINUTES_MAX,
    label="PACS session timeout, minutes")
PACS_SERVERS = Setting(SERVERS_SETTING, STR, "", label="PACS servers (JSON)")
PACS_CURRENT = Setting(CURRENT_SETTING, STR, "", label="PACS server in use")
# Diagnostics. The environment variables, when set, decide for the session.
LOG_DETAIL = Setting("diagnostics/log_detail", STR, LOG_NORMAL, choices=LOG_DETAILS,
                     label="Log detail")
LOG_PATHS = Setting("diagnostics/log_paths", BOOL, False,
                    label="Include file paths in the log")
TOKEN_KEY = Setting("diagnostics/token_key", STR, "",
                    label="Key for the log's path tokens")

CATALOGUE: tuple[Setting, ...] = (
    VERSION, EDITING, THEME, GEOMETRY, LAYOUT, TOOLS_SIDE, TOOLS_SHOWN,
    EXPLORER_ROOT, EXPLORER_SHOWN, EXPLORER_VIEW, LAYOUT_PRESETS, SPLITTER, TAGS_STATE,
    TAGS_SHOWN, TAGS_WIDTH, PANEL_SHOWN, PANEL_HEIGHT, PANEL_TAB, PROBLEMS_ERRORS,
    PROBLEMS_WARNINGS, RECENT_FILES, RECENT_LIMIT, RESTORE_SESSION, INITIAL_WINDOW,
    OPEN_SIZE, PIXEL_PROBE, WINDOW_PRESETS, BUILT_IN_PRESETS, DIFF_IGNORE, PACS_SESSION_MINUTES, PACS_SERVERS, PACS_CURRENT, LOG_DETAIL,
    LOG_PATHS, TOKEN_KEY,
)
#: Kept for the updater (feature idea 5, UPDATER_PLAN step 2c), which adds its
#: settings under this prefix to the catalogue when it is built.
UPDATE_PREFIX = "update/"


# ── Reading a stored value as its type ───────────────────────────────────────

class _Invalid(Exception):
    """A stored value that is not the setting's type."""


_TRUE = ("true", "1", "yes", "on")
_FALSE = ("false", "0", "no", "off", "")


def _coerce(setting: Setting, raw):
    """*raw*, as QSettings returned it, in *setting*'s type, or _Invalid."""
    kind = setting.kind
    if kind == BOOL:
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, int):
            return raw != 0
        if isinstance(raw, str) and raw.strip().lower() in _TRUE + _FALSE:
            return raw.strip().lower() in _TRUE
        raise _Invalid(raw)
    if kind == INT:
        if isinstance(raw, bool):
            raise _Invalid(raw)
        try:
            value = int(raw) if not isinstance(raw, str) else int(raw.strip())
        except (TypeError, ValueError):
            raise _Invalid(raw) from None
        if setting.minimum is not None:
            value = max(value, setting.minimum)
        if setting.maximum is not None:
            value = min(value, setting.maximum)
        return value
    if kind == STR:
        if isinstance(raw, str):
            return raw
        raise _Invalid(raw)
    if kind == LIST:
        # An INI file gives a one-entry list back as a bare string, and an
        # empty one as nothing at all.
        if isinstance(raw, str):
            return [raw]
        if isinstance(raw, (list, tuple)) and all(isinstance(v, str) for v in raw):
            return list(raw)
        raise _Invalid(raw)
    if kind == BYTES:
        if isinstance(raw, QByteArray):
            return raw if not raw.isEmpty() else _absent()
        if isinstance(raw, (bytes, bytearray)):
            return QByteArray(bytes(raw)) if raw else _absent()
        raise _Invalid(raw)
    raise ValueError(f"unknown kind {kind!r}")


class _Absent(Exception):
    """A stored value that stands for no value: an empty list or byte array."""


def _absent():
    raise _Absent()


def _default(setting: Setting):
    default = setting.default
    return list(default) if setting.kind == LIST else default


# ── The store ────────────────────────────────────────────────────────────────

class SettingsStore(QObject):
    """The catalogue's settings, read and written through *qsettings*."""

    #: (key, new value) after a value is set or reset; the value read back,
    #: so the default after a reset.
    changed = Signal(str, object)

    def __init__(self, qsettings, parent=None):
        super().__init__(parent)
        self.qsettings = qsettings
        migrate(qsettings)

    def stored(self, setting: Setting):
        """*setting*'s stored value in its type, or None: absent, or not a
        value the setting takes."""
        if setting.per_slot:
            raise ValueError(f"{setting.key} is kept per slot: use for_slot()")
        if not self.qsettings.contains(setting.key):
            return None
        raw = self.qsettings.value(setting.key)
        if raw is None:
            return None
        try:
            value = _coerce(setting, raw)
        except _Absent:
            return None
        except _Invalid:
            log.debug("Setting %s: stored value not a %s, default used",
                      setting.key, setting.kind)
            return None
        if setting.choices is not None and value not in setting.choices:
            log.debug("Setting %s: stored value not one it takes, default used",
                      setting.key)
            return None
        return value

    def get(self, setting: Setting):
        """*setting*'s value: what is stored, else its default."""
        value = self.stored(setting)
        return _default(setting) if value is None else value

    def is_default(self, setting: Setting) -> bool:
        return self.get(setting) == _default(setting)

    def set(self, setting: Setting, value):
        """Keep *value* for *setting*. A value it does not take is refused
        with ValueError: that is a mistake in the caller, not in the file."""
        if setting.per_slot:
            raise ValueError(f"{setting.key} is kept per slot: use for_slot()")
        try:
            checked = _coerce(setting, value)
        except (_Invalid, _Absent):
            raise ValueError(f"{setting.key} takes a {setting.kind}, not {value!r}") from None
        if setting.choices is not None and checked not in setting.choices:
            raise ValueError(f"{setting.key} takes one of {setting.choices}, not {value!r}")
        before = self.stored(setting)
        self.qsettings.setValue(setting.key, checked)
        if before != checked:
            self.changed.emit(setting.key, checked)

    def reset(self, setting: Setting):
        """Back to *setting*'s default, by forgetting what was stored."""
        if self.qsettings.contains(setting.key):
            self.qsettings.remove(setting.key)
            self.changed.emit(setting.key, _default(setting))


# ── Migration ────────────────────────────────────────────────────────────────

def _v0_to_v1(qsettings):
    """Before the store. The keys are kept as they were; only a key nothing
    reads any more is dropped: the image | tags split from before redesign
    step 7, when the tags sat on the left (session.SPLITTER's history)."""
    qsettings.remove("splitter_state")


#: For each version, the step that brings a store at it up to the next.
MIGRATIONS = {0: _v0_to_v1}


def migrate(qsettings) -> int:
    """Bring *qsettings* up to SCHEMA_VERSION; return the version it was at.

    Run each time a store is opened, and so a no-op once done. Settings from
    a newer build than this one are left as they are: this build reads what
    it knows and does not take the version back.
    """
    store_version = qsettings.value(VERSION.key, 0)
    try:
        found = int(store_version)
    except (TypeError, ValueError):
        found = 0
    if found > SCHEMA_VERSION:
        log.info("Settings are from a newer version (%d); left as they are", found)
        return found
    version = found
    while version < SCHEMA_VERSION:
        MIGRATIONS[version](qsettings)
        version += 1
    if found != SCHEMA_VERSION:
        qsettings.setValue(VERSION.key, SCHEMA_VERSION)
        log.info("Settings migrated from version %d to %d", found, SCHEMA_VERSION)
    return found
