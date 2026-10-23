"""The two colour themes, Dark 2026 and Quiet Light, and how they are applied.

The colours are the design system's tokens (``tokens.json`` in the DICOM
Viewer design system), copied here by name so that a value checked against
the design can be found by the same name in the code. They approximate VS
Code's Dark 2026 and Quiet Light by eye; the design system records that, and a
changed value needs its contrast checked again (4.5:1 for text, 3:1 for
control borders and the focus ring).

A theme is applied to the whole application at once: a palette, for what Qt
draws itself, and one style sheet, for the regions the design names. Widgets
take part by object name rather than by styling themselves, so a theme switch
reaches every one of them in the same step and none keeps a colour of its own.
"""

from __future__ import annotations

import atexit
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QColor, QPalette

#: Where the chosen theme is remembered, in the application's settings.
THEME_SETTING = "theme"

#: Dark 2026 first, as the design system asks.
DEFAULT_THEME = "dark"

#: Region sizes from the design system's ``size`` tokens, in pixels.
TITLE_BAR_HEIGHT = 36       # size-title-bar
ACTIVITY_RAIL_WIDTH = 48    # size-rail
SIDE_PANEL_WIDTH = 248      # size-side-panel
STATUS_BAR_HEIGHT = 24      # size-status-bar

#: Object names the style sheet gives a meaning to.
TITLE_BAR = "titleBar"
ACTIVITY_RAIL = "activityRail"
ACTIVITY_BUTTON = "activityButton"
EXPLORER = "explorer"
EXPLORER_HEAD = "explorerHead"
EXPLORER_LABEL = "explorerLabel"
EXPLORER_TREE = "explorerTree"
EXPLORER_PROGRESS = "explorerProgress"     # the Studies view's "Reading headers" block
EXPLORER_BAR = "explorerBar"               # its thin progress bar
FILE_STRIP_SCOPE = "fileStripScope"        # the strip's scope chip (D6)
FILE_STRIP_SCOPE_TITLE = "fileStripScopeTitle"
PACS_PAGE = "pacsPage"
PACS_HEAD = "pacsHead"
PACS_TITLE = "pacsTitle"
PACS_PICKER = "pacsPicker"
PACS_FORM = "pacsForm"
PACS_FIELD_LABEL = "pacsFieldLabel"
PACS_RESULTS = "pacsResults"
PACS_GROUP_OPEN = "pacsGroupOpen"      # a scan-type group's Open button
PACS_FOOTER = "pacsFooter"
PACS_DETAILS = "pacsDetails"
PACS_DETAILS_HEAD = "pacsDetailsHead"
PACS_DETAIL_TITLE = "pacsDetailTitle"
PACS_DETAILS_BODY = "pacsDetailsBody"
PACS_DETAILS_SCROLL = "pacsDetailsScroll"
PACS_DETAILS_ACTIONS = "pacsDetailsActions"
PACS_SERIES_ROW = "pacsSeriesRow"
PACS_SERIES_THUMB = "pacsSeriesThumb"   # the square standing in for a preview
PACS_SERIES_NAME = "pacsSeriesName"
FILE_STRIP = "fileStrip"
FILE_STRIP_BODY = "fileStripBody"
FILE_STRIP_COUNTER = "fileStripCounter"   # the strip's n / N
TAGS_PANEL = "tagsPanel"
TAGS_PANEL_HEAD = "tagsPanelHead"
TAGS_PANEL_LABEL = "tagsPanelLabel"
TAG_TREE = "tagTree"
TAGS_RAIL = "tagsRail"
TAGS_FILTER = "tagsFilter"
SLOT_GRID = "slotGrid"           # the slots side by side, a border between them
TOOL_RAIL = "toolRail"
TOOL_BUTTON = "toolButton"
TOOL_SEPARATOR = "toolSeparator"
VIEWPORT = "viewport"            # pixel data surface: black in both themes
VIEWPORT_TEXT = "viewportText"   # messages drawn on the viewport
HEADER_STRIP = "headerStrip"
HEADER_CAPTION = "headerCaption"
SECTOR_NOTE = "sectorNote"       # the note under a sector wheel
SECTOR_CARD = "sectorCard"       # one layout's card on the Sector Analysis tab (D8)
SECTOR_CARD_HEAD = "sectorCardHead"
SECTOR_CARD_TITLE = "sectorCardTitle"
SECTOR_CARD_FOOT = "sectorCardFoot"
SECTOR_EYE = "sectorEye"         # the outlined OD / OS badge
SECTOR_TABLE = "sectorTable"
MUTED_TEXT = "mutedText"         # secondary text on a panel or dialog
TAGS_FILTER_NOTICE = "tagsFilterNotice"   # "Filter … cleared to show this tag"
BOTTOM_PANEL = "bottomPanel"     # under the slots: Problems, and later tabs (D1)
BOTTOM_PANEL_BAR = "bottomPanelBar"
BOTTOM_PANEL_TABS = "bottomPanelTabs"
TAB_BADGE = "tabBadge"           # the count after a bottom panel tab's name
PROBLEMS_TABLE = "problemsTable"
PROBLEMS_FOOTER = "problemsFooter"
SETTINGS_DIALOG = "settingsDialog"       # the Settings window (D2)
SETTINGS_SEARCH = "settingsSearch"
SETTINGS_CATEGORIES = "settingsCategories"
SETTINGS_PAGE = "settingsPage"
SETTINGS_TITLE = "settingsTitle"
SETTINGS_ROW = "settingsRow"             # [changed="true"]: the accent bar
SETTINGS_LABEL = "settingsLabel"
SETTINGS_DESCRIPTION = "settingsDescription"
SETTINGS_FOOTER = "settingsFooter"


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    colors: dict[str, str]

    def __getitem__(self, token: str) -> str:
        return self.colors[token]


# Each token's use is in the design system; the short notes here are only
# what the style sheet below relies on.
DARK = Theme("dark", "Dark 2026", {
    "title-bg": "#191a1b",
    "title-fg": "#bfbfbf",
    "rail-bg": "#191a1b",
    "rail-fg": "#8c8c8c",        # activity rail icons
    "rail-fg-on": "#e6e6e6",     # the open panel's icon
    "chrome-bg": "#191a1b",      # panels, toolbar, tabs
    "editor-bg": "#121314",      # workspace: the tag tree
    "field-bg": "#1e1f20",
    "border": "#2a2b2c",         # decorative dividers only
    "border-strong": "#6e6e6e",  # control borders, 3:1
    "fg": "#bfbfbf",
    "fg-strong": "#e6e6e6",
    "fg-muted": "#8c8c8c",
    "caption-fg": "#a0a0a0",     # captions under inactive file previews
    "selection": "#1f3a47",      # text on it is fg-strong
    "accent": "#3994bc",         # focus ring and active markers, never small text
    "btn-bg": "#26708f",
    "btn-fg": "#ffffff",
    "status-bg": "#191a1b",
    "status-fg": "#bfbfbf",
    "viewport": "#000000",
    "overlay-fg": "#d6d6d6",
    "hover": "rgba(127, 127, 127, 0.16)",
    "pressed": "rgba(127, 127, 127, 0.28)",
    "error-fg": "#f48771",       # error icon and count (D1), 4.5:1 on chrome and editor
    "warning-fg": "#cca700",     # warning icon and count (D1)
    "modified-fg": "#e2c08d",    # edited-row dot and Changes markers (D7)
})

LIGHT = Theme("light", "Quiet Light", {
    "title-bg": "#c4b7d7",
    "title-fg": "#333333",
    "rail-bg": "#ededf5",
    "rail-fg": "#6b6b6b",
    "rail-fg-on": "#705697",
    "chrome-bg": "#f2f2f2",
    "editor-bg": "#f5f5f5",
    "field-bg": "#ffffff",
    "border": "#d8d8e0",
    "border-strong": "#8a8a96",
    "fg": "#333333",
    "fg-strong": "#1f1f1f",
    "fg-muted": "#6b6b6b",
    "caption-fg": "#4a4a4a",
    "selection": "#c4d9b1",
    "accent": "#705697",
    "btn-bg": "#705697",
    "btn-fg": "#ffffff",
    "status-bg": "#705697",
    "status-fg": "#ffffff",
    "viewport": "#000000",
    "overlay-fg": "#d6d6d6",
    "hover": "rgba(127, 127, 127, 0.16)",
    "pressed": "rgba(127, 127, 127, 0.28)",
    "error-fg": "#a31515",
    "warning-fg": "#7a5800",
    "modified-fg": "#895503",
})

THEMES: dict[str, Theme] = {theme.id: theme for theme in (DARK, LIGHT)}


_active: Theme = THEMES[DEFAULT_THEME]


def active_theme() -> Theme:
    """The theme the application is drawn in now, for widgets that paint themselves."""
    return _active


def color(token: str, theme: Theme | None = None) -> QColor:
    """The colour of *token* in *theme* (the active one by default).

    Handles the ``rgba(r, g, b, a)`` washes (``hover``, ``pressed``) as well as
    hex, since a custom-painted widget cannot hand those to the style sheet.
    """
    value = (theme or _active)[token]
    if value.startswith("rgba"):
        r, g, b, a = (float(part) for part in value[5:-1].split(","))
        return QColor(int(r), int(g), int(b), round(a * 255))
    return QColor(value)


def theme_named(theme_id) -> Theme:
    """The theme *theme_id* names; the default for anything it does not."""
    return THEMES.get(theme_id, THEMES[DEFAULT_THEME])


def palette_for(theme: Theme) -> QPalette:
    """The palette Qt draws its own parts with: scroll bars, sliders, checks."""
    c = {name: QColor(value) for name, value in theme.colors.items()
         if value.startswith("#")}
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: c["chrome-bg"],
        QPalette.ColorRole.WindowText: c["fg"],
        QPalette.ColorRole.Base: c["editor-bg"],
        QPalette.ColorRole.AlternateBase: c["chrome-bg"],
        QPalette.ColorRole.Text: c["fg"],
        QPalette.ColorRole.BrightText: c["fg-strong"],
        QPalette.ColorRole.Button: c["chrome-bg"],
        QPalette.ColorRole.ButtonText: c["fg"],
        QPalette.ColorRole.Highlight: c["selection"],
        QPalette.ColorRole.HighlightedText: c["fg-strong"],
        QPalette.ColorRole.ToolTipBase: c["field-bg"],
        QPalette.ColorRole.ToolTipText: c["fg-strong"],
        QPalette.ColorRole.PlaceholderText: c["fg-muted"],
        QPalette.ColorRole.Link: c["accent"],
        # The bevel roles: the Fusion style draws frames and grooves with these.
        # Mid doubles as the dimmed text colour (the tree's "Item i" rows), so
        # it is the muted text token, which passes as text.
        QPalette.ColorRole.Light: c["field-bg"],
        QPalette.ColorRole.Midlight: c["border"],
        QPalette.ColorRole.Mid: c["fg-muted"],
        QPalette.ColorRole.Dark: c["border-strong"],
        QPalette.ColorRole.Shadow: c["border-strong"],
    }
    for role, color in roles.items():
        palette.setColor(role, color)
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, c["fg-muted"])
    return palette


_image_dir: Path | None = None


def _image_file(name: str, color: str, stroke: float = 2.0) -> str:
    """A file holding icon *name* stroked in *color*, for the style sheet.

    A style sheet takes its images from files only, so the check box's mark
    is written once per colour to a folder of this process's own, removed
    when it ends.
    """
    global _image_dir
    from dicomviewer.ui.icons import svg
    if _image_dir is None:
        _image_dir = Path(tempfile.mkdtemp(prefix="dicomviewer-style-"))
        atexit.register(shutil.rmtree, _image_dir, True)
    path = _image_dir / f"{name}-{color.lstrip('#')}.svg"
    if not path.exists():
        path.write_text(svg(name, color, stroke), encoding="utf-8")
    return path.as_posix()


def stylesheet_for(theme: Theme) -> str:
    """The application style sheet: the regions and controls the design draws."""
    t = theme
    return f"""
QToolBar {{
    background: {t['chrome-bg']}; border: none;
    border-bottom: 1px solid {t['border']}; spacing: 8px; padding: 2px 8px;
}}
QToolBar QLabel {{ color: {t['fg']}; }}
QToolButton {{
    color: {t['fg']}; background: transparent; border: none;
    border-radius: 4px; padding: 3px 6px;
}}
QToolButton:hover {{ background: {t['hover']}; }}
QToolButton:pressed, QToolButton:checked {{ background: {t['pressed']}; }}
QToolButton:disabled {{ color: {t['fg-muted']}; }}
QToolButton:focus {{ outline: none; border: 1px solid {t['accent']}; }}

QLineEdit {{
    background: {t['field-bg']}; color: {t['fg-strong']};
    border: 1px solid {t['border-strong']}; border-radius: 4px; padding: 3px 6px;
    selection-background-color: {t['selection']}; selection-color: {t['fg-strong']};
}}
QLineEdit:focus {{ border-color: {t['accent']}; }}

QSpinBox {{
    background: {t['field-bg']}; color: {t['fg-strong']};
    border: 1px solid {t['border-strong']}; border-radius: 4px; padding: 2px 4px;
    selection-background-color: {t['selection']}; selection-color: {t['fg-strong']};
}}
QSpinBox:focus {{ border-color: {t['accent']}; }}
QSpinBox:disabled {{ color: {t['fg-muted']}; border-color: {t['border']}; }}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border; width: 16px; border: none; background: transparent;
}}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {t['hover']}; }}
QSpinBox::up-arrow {{ image: url("{_image_file('chevron-up', t['fg'], 1.6)}"); width: 9px; height: 9px; }}
QSpinBox::down-arrow {{ image: url("{_image_file('chevron-down', t['fg'], 1.6)}"); width: 9px; height: 9px; }}
QSpinBox::up-arrow:disabled, QSpinBox::up-arrow:off {{
    image: url("{_image_file('chevron-up', t['border-strong'], 1.6)}");
}}
QSpinBox::down-arrow:disabled, QSpinBox::down-arrow:off {{
    image: url("{_image_file('chevron-down', t['border-strong'], 1.6)}");
}}

QCheckBox {{ color: {t['fg']}; spacing: 6px; }}
QCheckBox:disabled {{ color: {t['fg-muted']}; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border-radius: 3px;
    background: {t['field-bg']}; border: 1px solid {t['border-strong']};
}}
QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:focus {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked {{
    background: {t['btn-bg']}; border-color: {t['btn-bg']};
    image: url("{_image_file('check', t['btn-fg'])}");
}}
QCheckBox::indicator:disabled {{ background: {t['chrome-bg']}; border-color: {t['border']}; }}
QRadioButton {{ color: {t['fg']}; spacing: 6px; }}
QRadioButton:disabled {{ color: {t['fg-muted']}; }}
QRadioButton::indicator {{
    width: 12px; height: 12px; border-radius: 7px;
    background: {t['field-bg']}; border: 1px solid {t['border-strong']};
}}
QRadioButton::indicator:hover {{ border-color: {t['accent']}; }}
QRadioButton::indicator:checked {{ background: {t['btn-fg']}; border: 4px solid {t['btn-bg']}; width: 6px; height: 6px; }}
QRadioButton::indicator:disabled {{ background: {t['chrome-bg']}; border-color: {t['border']}; }}
QRadioButton::indicator:checked:disabled {{
    background: {t['chrome-bg']}; border: 4px solid {t['border-strong']};
}}
QCheckBox::indicator:checked:disabled {{
    background: {t['border-strong']}; border-color: {t['border-strong']};
    image: url("{_image_file('check', t['chrome-bg'])}");
}}

QPushButton {{
    background: transparent; color: {t['fg']};
    border: 1px solid {t['border-strong']}; border-radius: 4px; padding: 4px 16px;
}}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['pressed']}; }}
QPushButton:default {{
    background: {t['btn-bg']}; color: {t['btn-fg']}; border-color: {t['btn-bg']};
}}
QPushButton:focus {{ border: 2px solid {t['accent']}; padding: 3px 15px; }}
QPushButton:disabled {{ color: {t['fg-muted']}; border-color: {t['border']}; }}

QMenuBar {{ background: {t['title-bg']}; color: {t['title-fg']}; }}
QMenuBar::item:selected {{ background: {t['hover']}; }}
QMenu {{
    background: {t['chrome-bg']}; color: {t['fg']};
    border: 1px solid {t['border-strong']}; padding: 4px 0;
}}
QMenu::item {{ padding: 4px 24px 4px 20px; }}
QMenu::item:selected {{ background: {t['selection']}; color: {t['fg-strong']}; }}
QMenu::item:disabled {{ color: {t['fg-muted']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 8px; }}

QToolTip {{
    background: {t['field-bg']}; color: {t['fg-strong']};
    border: 1px solid {t['border-strong']};
}}

QToolBar#{TITLE_BAR} {{
    background: {t['title-bg']}; border-bottom: 1px solid {t['border']};
    padding: 0 8px;
}}
QToolBar#{TITLE_BAR} QLabel, QToolBar#{TITLE_BAR} QToolButton {{ color: {t['title-fg']}; }}
QToolBar#{TITLE_BAR} QToolButton:disabled {{ color: {t['fg-muted']}; }}
QToolBar#{TITLE_BAR} QMenuBar {{ background: transparent; color: {t['title-fg']}; }}
QMenuBar::item {{ background: transparent; padding: 0 8px; border-radius: 4px; }}

QWidget#{ACTIVITY_RAIL} {{
    background: {t['rail-bg']}; border-right: 1px solid {t['border']};
}}

QScrollArea#{FILE_STRIP} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QWidget#{FILE_STRIP_BODY} {{ background: {t['chrome-bg']}; }}
QLabel#{FILE_STRIP_COUNTER} {{
    background: {t['chrome-bg']}; color: {t['caption-fg']}; font-size: 11px;
    border-left: 1px solid {t['border']};
}}
QFrame#{FILE_STRIP_SCOPE} {{
    background: {t['chrome-bg']}; border: none; border-right: 1px solid {t['border']};
}}
QLabel#{FILE_STRIP_SCOPE_TITLE} {{ color: {t['fg-strong']}; font-size: 12px; }}
QScrollArea#{FILE_STRIP} QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollArea#{FILE_STRIP} QScrollBar::handle:horizontal {{
    background: {t['border-strong']}; border-radius: 4px; min-width: 24px;
}}
QScrollArea#{FILE_STRIP} QScrollBar::add-line, QScrollArea#{FILE_STRIP} QScrollBar::sub-line {{
    width: 0; height: 0;
}}

QStatusBar {{
    background: {t['status-bg']}; color: {t['status-fg']};
    border-top: 1px solid {t['border']}; font-size: 12px;
}}
QStatusBar QLabel {{ color: {t['status-fg']}; padding: 0 6px; }}
QStatusBar::item {{ border: none; }}

QSplitter::handle {{ background: {t['border']}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}

QTreeView {{
    background: {t['editor-bg']}; alternate-background-color: {t['chrome-bg']};
    color: {t['fg']}; border: none;
    selection-background-color: {t['selection']}; selection-color: {t['fg-strong']};
}}
QWidget#{TAGS_PANEL} {{ background: {t['chrome-bg']}; }}
QWidget#{SLOT_GRID} {{ background: {t['border']}; }}
QWidget#{TOOL_RAIL} {{
    background: {t['chrome-bg']}; border: none; border-left: 1px solid {t['border']};
}}
QToolButton#{TOOL_BUTTON} {{
    background: transparent; border: none; border-radius: 0; padding: 0;
}}
QToolButton#{TOOL_BUTTON}:hover {{ background: {t['hover']}; }}
QToolButton#{TOOL_BUTTON}:checked {{
    background: {t['selection']}; border-right: 2px solid {t['accent']};
}}
QToolButton#{TOOL_BUTTON}:focus {{ border: 1px solid {t['accent']}; }}
QToolButton#{TOOL_BUTTON}::menu-indicator {{ image: none; width: 0; }}
QWidget#{TOOL_RAIL}[side="left"] {{
    border-left: none; border-right: 1px solid {t['border']};
}}
QWidget#{TOOL_RAIL}[side="left"] QToolButton#{TOOL_BUTTON}:checked {{
    border-right: none; border-left: 2px solid {t['accent']};
}}
QFrame#{TOOL_SEPARATOR} {{ background: {t['border']}; border: none; }}
QToolButton#{ACTIVITY_BUTTON} {{
    background: transparent; border: none; border-radius: 0; padding: 0;
}}
QToolButton#{ACTIVITY_BUTTON}:hover {{ background: {t['hover']}; }}
QToolButton#{ACTIVITY_BUTTON}:checked {{
    background: transparent; border-left: 2px solid {t['accent']};
}}
QToolButton#{ACTIVITY_BUTTON}:focus {{ border: 1px solid {t['accent']}; }}
QWidget#{EXPLORER} {{
    background: {t['chrome-bg']}; border: none; border-right: 1px solid {t['border']};
}}
QFrame#{EXPLORER_HEAD} {{ background: {t['chrome-bg']}; border: none; }}
QLabel#{EXPLORER_LABEL} {{
    color: {t['fg-muted']}; font-size: 11px;
}}
QTreeWidget#{EXPLORER_TREE} {{
    background: {t['chrome-bg']}; color: {t['fg']}; border: none;
    selection-background-color: {t['selection']}; selection-color: {t['fg-strong']};
}}
QTreeWidget#{EXPLORER_TREE}::item {{ height: 24px; border: none; }}
QTreeWidget#{EXPLORER_TREE}::branch {{ image: none; border-image: none; }}
QTreeWidget#{EXPLORER_TREE}::item:hover {{ background: {t['hover']}; }}
QTreeWidget#{EXPLORER_TREE}::item:selected {{
    background: {t['selection']}; color: {t['fg-strong']};
}}
QFrame#{EXPLORER_HEAD} QToolButton:checked {{
    background: {t['selection']}; border-radius: 4px;
}}
QFrame#{EXPLORER_PROGRESS} {{ background: {t['chrome-bg']}; border: none; }}
QProgressBar#{EXPLORER_BAR} {{
    background: {t['border']}; border: none; border-radius: 1px;
}}
QProgressBar#{EXPLORER_BAR}::chunk {{ background: {t['accent']}; border-radius: 1px; }}
QWidget#{PACS_PAGE} {{ background: {t['editor-bg']}; }}
QFrame#{PACS_HEAD} {{
    background: {t['editor-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QLabel#{PACS_TITLE} {{ color: {t['fg-strong']}; font-size: 15px; font-weight: 600; }}
QToolButton#{PACS_PICKER} {{
    background: {t['field-bg']}; color: {t['fg']}; padding: 0 10px;
    border: 1px solid {t['border']}; border-radius: 4px;
}}
QToolButton#{PACS_PICKER}::menu-indicator {{ image: none; width: 0; }}
QToolButton#{PACS_PICKER}:hover {{ background: {t['hover']}; }}
QFrame#{PACS_FORM} {{
    background: {t['editor-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QLabel#{PACS_FIELD_LABEL} {{ color: {t['fg-muted']}; font-size: 12px; }}
QTreeWidget#{PACS_RESULTS} {{
    background: {t['editor-bg']}; color: {t['fg']}; border: none;
    selection-background-color: {t['selection']}; selection-color: {t['fg-strong']};
}}
QTreeWidget#{PACS_RESULTS}::item {{
    height: 36px; border: none; border-bottom: 1px solid {t['border']};
    padding: 0 6px;
}}
QTreeWidget#{PACS_RESULTS}::item:hover {{ background: {t['hover']}; }}
QTreeWidget#{PACS_RESULTS}::item:selected {{
    background: {t['selection']}; color: {t['fg-strong']};
}}
QTreeWidget#{PACS_RESULTS} QHeaderView::section {{
    background: {t['editor-bg']}; color: {t['fg-muted']}; padding: 8px 6px;
    border: none; border-bottom: 1px solid {t['border']};
}}
QPushButton#{PACS_GROUP_OPEN} {{
    background: transparent; color: {t['fg']}; padding: 0 8px; font-size: 12px;
    border: 1px solid {t['border']}; border-radius: 4px;
}}
QPushButton#{PACS_GROUP_OPEN}:hover {{ background: {t['hover']}; }}
QPushButton#{PACS_GROUP_OPEN}:focus {{ border-color: {t['accent']}; }}
QFrame#{PACS_FOOTER} {{
    background: {t['editor-bg']}; border: none; border-top: 1px solid {t['border']};
}}
QFrame#{PACS_DETAILS} {{
    background: {t['chrome-bg']}; border: none; border-left: 1px solid {t['border']};
}}
QFrame#{PACS_DETAILS_HEAD} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QLabel#{PACS_DETAIL_TITLE} {{ color: {t['fg-strong']}; font-size: 15px; font-weight: 600; }}
QScrollArea#{PACS_DETAILS_SCROLL}, QWidget#{PACS_DETAILS_BODY} {{
    background: {t['chrome-bg']}; border: none;
}}
QFrame#{PACS_SERIES_ROW} {{ background: transparent; border: none; }}
QFrame#{PACS_SERIES_ROW}:hover {{ background: {t['hover']}; }}
QLabel#{PACS_SERIES_THUMB} {{
    background: {t['editor-bg']}; color: {t['fg-muted']}; font-size: 11px;
    border: 1px solid {t['border']}; border-radius: 4px;
}}
QLabel#{PACS_SERIES_NAME} {{ color: {t['fg-strong']}; }}
QFrame#{PACS_DETAILS_ACTIONS} {{
    background: {t['chrome-bg']}; border: none; border-top: 1px solid {t['border']};
}}
QWidget#slotA, QWidget#slotB, QWidget#slotC, QWidget#slotD {{
    background: {t['chrome-bg']};
}}
QFrame#{TAGS_PANEL_HEAD} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QLabel#{TAGS_PANEL_LABEL} {{
    color: {t['fg-muted']}; font-size: 11px; font-weight: 600;
}}
QTreeView#{TAG_TREE} {{ background: {t['chrome-bg']}; }}
QFrame#{TAGS_FILTER} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QHeaderView::section {{
    background: {t['chrome-bg']}; color: {t['fg-muted']}; padding: 4px 8px;
    border: none; border-right: 1px solid {t['border']};
    border-bottom: 1px solid {t['border']};
}}

QTabWidget::pane {{ border: none; border-top: 1px solid {t['border']}; }}
QTabBar::tab {{
    background: {t['chrome-bg']}; color: {t['fg-muted']}; padding: 6px 14px;
    border: none; border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{ background: {t['hover']}; }}
QTabBar::tab:selected {{ color: {t['fg-strong']}; border-bottom-color: {t['accent']}; }}

QFrame#{TAGS_FILTER_NOTICE} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QFrame#{BOTTOM_PANEL} {{ background: {t['editor-bg']}; border: none; }}
QFrame#{BOTTOM_PANEL_BAR} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QTabBar#{BOTTOM_PANEL_TABS}::tab {{
    font-size: 11px; font-weight: 600; padding: 0 12px; height: 33px;
}}
QLabel#{TAB_BADGE} {{
    background: {t['btn-bg']}; color: {t['btn-fg']}; border-radius: 7px;
    font-size: 10px; font-weight: 600; padding: 0 5px;
}}
QTreeWidget#{PROBLEMS_TABLE} {{
    background: {t['editor-bg']}; color: {t['fg']}; border: none;
    selection-background-color: {t['selection']}; selection-color: {t['fg-strong']};
}}
QTreeWidget#{PROBLEMS_TABLE}::item {{ height: 26px; border: none; padding: 0 4px; }}
QTreeWidget#{PROBLEMS_TABLE}::item:hover {{ background: {t['hover']}; }}
QTreeWidget#{PROBLEMS_TABLE}::item:selected {{
    background: {t['selection']}; color: {t['fg-strong']};
}}
QLabel#{PROBLEMS_FOOTER} {{
    background: {t['editor-bg']}; color: {t['fg-muted']}; font-size: 12px;
    border-top: 1px solid {t['border']}; padding: 4px 12px;
}}

QDialog#{SETTINGS_DIALOG} {{ background: {t['editor-bg']}; }}
QFrame#{SETTINGS_SEARCH}, QFrame#{SETTINGS_FOOTER} {{
    background: {t['chrome-bg']}; border: none;
}}
QFrame#{SETTINGS_SEARCH} {{ border-bottom: 1px solid {t['border']}; }}
QFrame#{SETTINGS_FOOTER} {{ border-top: 1px solid {t['border']}; }}
QListWidget#{SETTINGS_CATEGORIES} {{
    background: {t['chrome-bg']}; color: {t['fg']}; border: none;
    border-right: 1px solid {t['border']}; outline: none;
}}
QListWidget#{SETTINGS_CATEGORIES}::item {{ border: none; border-left: 2px solid transparent; }}
QListWidget#{SETTINGS_CATEGORIES}::item:hover {{ background: {t['hover']}; }}
QListWidget#{SETTINGS_CATEGORIES}::item:selected {{
    background: {t['selection']}; color: {t['fg-strong']};
    border-left: 2px solid {t['accent']};
}}
QListWidget#{SETTINGS_CATEGORIES} QLabel {{ background: transparent; }}
QScrollArea#{SETTINGS_PAGE}, QWidget#{SETTINGS_PAGE} {{ background: {t['editor-bg']}; }}
QLabel#{SETTINGS_TITLE} {{ color: {t['fg-strong']}; font-size: 15px; font-weight: 600; }}
QFrame#{SETTINGS_ROW} {{
    background: transparent; border: none; border-bottom: 1px solid {t['border']};
    border-left: 2px solid transparent;
}}
QFrame#{SETTINGS_ROW}[changed="true"] {{ border-left: 2px solid {t['accent']}; }}
QLabel#{SETTINGS_LABEL} {{ color: {t['fg-strong']}; }}
QLabel#{SETTINGS_DESCRIPTION} {{ color: {t['fg-muted']}; font-size: 12px; }}

QFrame#{HEADER_STRIP} {{
    background: {t['chrome-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QLabel#{HEADER_CAPTION}, QLabel#{MUTED_TEXT} {{ color: {t['fg-muted']}; }}

#{VIEWPORT}, #{VIEWPORT} > #qt_scrollarea_viewport {{ background: {t['viewport']}; }}
QLabel#{VIEWPORT_TEXT} {{
    background: transparent; color: {t['overlay-fg']}; font-size: 13px;
}}
QLabel#{SECTOR_NOTE} {{
    background: transparent; color: {t['overlay-fg']}; font-size: 11px;
}}
QFrame#{SECTOR_CARD} {{ background: {t['editor-bg']}; border: 1px solid {t['border']}; }}
QFrame#{SECTOR_CARD_HEAD} {{
    background: {t['editor-bg']}; border: none; border-bottom: 1px solid {t['border']};
}}
QLabel#{SECTOR_CARD_TITLE} {{ color: {t['fg-strong']}; font-weight: 600; }}
QLabel#{SECTOR_CARD_FOOT} {{ color: {t['fg-muted']}; font-size: 11px; }}
QLabel#{SECTOR_EYE} {{
    color: {t['fg']}; border: 1px solid {t['border-strong']}; border-radius: 3px;
    padding: 1px 6px; font-size: 11px;
}}
QTableWidget#{SECTOR_TABLE} {{ background: {t['editor-bg']}; border: none; }}
"""


def apply_theme(app, theme: Theme) -> None:
    """Draw the whole of *app* in *theme*.

    Fusion, because it is the style that draws from the palette on every
    platform: the native macOS and Windows styles ignore much of it, and the
    two themes would look like neither the design nor each other there.
    """
    global _active
    _active = theme
    if app.style().name().lower() != "fusion":
        app.setStyle("Fusion")
    app.setPalette(palette_for(theme))
    app.setStyleSheet(stylesheet_for(theme))
