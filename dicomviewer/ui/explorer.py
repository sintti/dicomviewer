"""The explorer: a folder tree beside the activity rail, as VS Code has.

Redesign step 16. The panel is ``size-side-panel`` wide, closed at first, and
opened from the activity rail or the title bar. It shows only folders the
user has given the viewer: the one chosen with its Open Folder button, and
the folder of the file on screen when that lies outside it, never a folder
above either. The open file's folder is unfolded and the file highlighted;
choosing a file opens it, which in another folder refreshes the file strip.
Folders are read when unfolded, so a large tree costs nothing until it is
looked at.

The heading switches between that tree, Folders, and Studies (D6), which
groups the files under the same folder by patient, study and series.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QStackedWidget, QToolButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.core.paths import is_browsable, natural_key
from dicomviewer.diagnostics import get_logger, path_for_log
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.study_browser import StudyBrowser

log = get_logger(__name__)

#: The heading's height, and a row's, from the design.
EXPLORER_HEAD_HEIGHT = 35
EXPLORER_ROW_HEIGHT = 24
EXPLORER_INDENT = 14

#: Where each item keeps its path, and whether it is a folder.
PATH_ROLE = Qt.ItemDataRole.UserRole
FOLDER_ROLE = Qt.ItemDataRole.UserRole + 1
#: A folder not yet read has this one child, so that it can be unfolded.
_UNREAD = "…"
#: The explorer's two views (D6).
FOLDERS, STUDIES = "folders", "studies"
VIEWS = (FOLDERS, STUDIES)


def _inside(path: str, folder: str) -> bool:
    """Whether *path* is *folder* or lies somewhere under it."""
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:                  # different drives
        return False


class ExplorerPanel(QWidget):
    """The EXPLORER heading, its Open Folder and Refresh buttons, and the tree."""

    #: A file chosen in the tree, to open.
    file_requested = Signal(str)
    #: The Open Folder button was pressed.
    open_folder_requested = Signal()
    #: The heading switched to FOLDERS or STUDIES.
    view_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.EXPLORER)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(themes.SIDE_PANEL_WIDTH)
        self.setAccessibleName("Explorer")
        self._root: str | None = None       # the folder the user chose
        self._current: str | None = None    # the file on screen
        self._view = FOLDERS

        self.head = QFrame()
        self.head.setObjectName(themes.EXPLORER_HEAD)
        self.head.setFixedHeight(EXPLORER_HEAD_HEIGHT)
        head = QHBoxLayout(self.head)
        head.setContentsMargins(16, 0, 6, 0)
        head.setSpacing(2)
        self.label = QLabel("EXPLORER")
        self.label.setObjectName(themes.EXPLORER_LABEL)
        self.label.setAccessibleName("Explorer")
        font = self.label.font()
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        self.label.setFont(font)
        head.addWidget(self.label)
        head.addStretch(1)
        self.open_button = self._head_button("Open folder", "Choose the folder to explore")
        self.open_button.clicked.connect(self.open_folder_requested)
        head.addWidget(self.open_button)
        # Folders or Studies: exactly one pressed (D6).
        self.view_buttons: dict[str, QToolButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for view, name, hint in (
                (FOLDERS, "Folders", "Show the folders and their files"),
                (STUDIES, "Studies", "Group the files by patient, study and series")):
            button = self._head_button(name, hint)
            button.setCheckable(True)
            button.setChecked(view == FOLDERS)
            button.clicked.connect(lambda _checked=False, v=view: self.set_view(v))
            group.addButton(button)
            head.addWidget(button)
            self.view_buttons[view] = button
        self.refresh_button = self._head_button("Refresh folder", "Read the folders again")
        self.refresh_button.clicked.connect(self.refresh_view)
        head.addWidget(self.refresh_button)

        self.tree = QTreeWidget()
        self.tree.setObjectName(themes.EXPLORER_TREE)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)     # the chevrons are the icons
        self.tree.setIndentation(EXPLORER_INDENT)
        self.tree.setUniformRowHeights(True)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setFrameShape(QFrame.Shape.NoFrame)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.setAccessibleName("Folders and files")
        self.tree.itemExpanded.connect(self._on_expanded)
        self.tree.itemCollapsed.connect(self._paint_item)
        self.tree.itemClicked.connect(self._on_chosen)
        self.tree.itemActivated.connect(self._on_activated)

        self.studies = StudyBrowser()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.tree)
        self.pages.addWidget(self.studies)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 1, 0)       # the border on the right
        layout.setSpacing(0)
        layout.addWidget(self.head)
        layout.addWidget(self.pages, stretch=1)
        self.paint_icons()

    def _head_button(self, name: str, hint: str) -> QToolButton:
        button = QToolButton()
        button.setFixedSize(24, 24)
        button.setAutoRaise(True)
        button.setToolTip(name)
        button.setAccessibleName(name)
        button.setAccessibleDescription(hint)
        return button

    # ── What is shown ────────────────────────────────────────────────────────

    @property
    def root(self) -> str | None:
        """The folder the user chose to explore, if any."""
        return self._root

    def set_root(self, folder: str | None):
        """Explore *folder*, which the user chose, and show it."""
        self._root = os.path.abspath(folder) if folder else None
        self.refresh()
        self._follow_studies(again=True)

    # ── Folders or Studies (D6) ──────────────────────────────────────────────

    @property
    def view(self) -> str:
        return self._view

    def set_view(self, view: str):
        """Show the FOLDERS tree or the STUDIES grouping."""
        if view not in VIEWS:
            raise ValueError(f"not an explorer view: {view!r}")
        self.view_buttons[view].setChecked(True)
        changed = view != self._view
        self._view = view
        self.pages.setCurrentWidget(self.studies if view == STUDIES else self.tree)
        self.refresh_button.setToolTip(
            "Read the headers again" if view == STUDIES else "Refresh folder")
        self._follow_studies()
        if changed:
            self.view_changed.emit(view)

    def studies_folder(self) -> str | None:
        """The folder Studies groups: the chosen one, else the open file's."""
        if self._root and os.path.isdir(self._root):
            return self._root
        return os.path.dirname(self._current) if self._current else None

    def _follow_studies(self, again: bool = False):
        """Studies, while it is shown, groups the folder in force; *again*
        reads it again even if it is the same one."""
        if self._view != STUDIES or self.isHidden():
            return
        folder = self.studies_folder()
        if again and folder and folder == self.studies.folder:
            self.studies.rescan()
        else:
            self.studies.set_folder(folder)
        self.studies.select_file(self._current)

    def refresh_view(self):
        """The heading's Refresh: the folders, or the headers, read again."""
        if self._view == STUDIES:
            self._follow_studies(again=True)
        else:
            self.refresh()

    def reveal(self, path: str):
        """Unfold the folders down to *path* and select it (Show in Folders)."""
        self._highlight(os.path.abspath(path))

    def roots(self) -> list[str]:
        """The top folders: the chosen one, and the open file's if outside it."""
        roots = []
        if self._root and os.path.isdir(self._root):
            roots.append(self._root)
        if self._current:
            folder = os.path.dirname(self._current)
            if not any(_inside(folder, root) for root in roots):
                roots.append(folder)
        return roots

    def show_file(self, path: str | None):
        """Unfold *path*'s folder and highlight it: the file on screen."""
        path = os.path.abspath(path) if path else None
        if not (path == self._current and self._item_for(path) is not None):
            old_roots = self.roots()
            self._current = path
            if self.roots() != old_roots or not self.tree.topLevelItemCount():
                self.refresh()
            else:
                self._highlight()
        self._follow_studies()

    def refresh(self):
        """Read the folders again, keeping what was unfolded."""
        unfolded = {item.data(0, PATH_ROLE) for item in self._items()
                    if item.isExpanded()}
        self.tree.clear()
        for root in self.roots():
            item = self._folder_item(root, os.path.basename(root) or root)
            item.setText(0, item.text(0).upper())
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
            self.tree.addTopLevelItem(item)
            item.setExpanded(True)
        # Unfolding a folder reads it, which may bring one that was unfolded.
        again = True
        while again:
            again = False
            for item in list(self._items()):
                if item.data(0, PATH_ROLE) in unfolded and not item.isExpanded():
                    item.setExpanded(True)
                    again = True
        self._highlight()

    # ── The tree ─────────────────────────────────────────────────────────────

    def _folder_item(self, path: str, name: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([name])
        item.setData(0, PATH_ROLE, path)
        item.setData(0, FOLDER_ROLE, True)
        item.setToolTip(0, path)
        item.addChild(QTreeWidgetItem([_UNREAD]))
        self._paint_item(item)
        return item

    def _file_item(self, path: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([os.path.basename(path)])
        item.setData(0, PATH_ROLE, path)
        item.setData(0, FOLDER_ROLE, False)
        item.setToolTip(0, path)
        self._paint_item(item)
        return item

    def _read(self, item: QTreeWidgetItem):
        """List *item*'s folder into it, once: folders first, then files."""
        if not (item.childCount() == 1 and item.child(0).data(0, PATH_ROLE) is None):
            return
        item.takeChild(0)
        folder = item.data(0, PATH_ROLE)
        folders, files = [], []
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.startswith("."):
                        continue
                    if entry.is_dir():
                        folders.append(entry)
                    elif entry.is_file() and is_browsable(entry.name):
                        files.append(entry)
        except OSError as e:
            log.warning("Explorer could not list %s: %s: %s",
                        path_for_log(folder), type(e).__name__, e)
            return
        by_name = lambda entry: natural_key(entry.name)
        for entry in sorted(folders, key=by_name):
            item.addChild(self._folder_item(entry.path, entry.name))
        for entry in sorted(files, key=by_name):
            item.addChild(self._file_item(entry.path))

    def _items(self):
        """Every item read so far, depth first."""
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop(0)
            if item.data(0, PATH_ROLE) is None:
                continue
            yield item
            stack[:0] = [item.child(i) for i in range(item.childCount())]

    def _item_for(self, path: str | None) -> QTreeWidgetItem | None:
        if path is None:
            return None
        return next((item for item in self._items()
                     if item.data(0, PATH_ROLE) == path), None)

    def _highlight(self, path: str | None = None):
        """Unfold the folders down to *path* (the open file's by default),
        and select it."""
        self.tree.clearSelection()
        path = path or self._current
        if not path:
            return
        level = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while level:
            item = next((i for i in level if i.data(0, PATH_ROLE) == path
                         or (i.data(0, FOLDER_ROLE) and _inside(path, i.data(0, PATH_ROLE)))),
                        None)
            if item is None:
                return
            if not item.data(0, FOLDER_ROLE):
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                return
            item.setExpanded(True)
            level = [item.child(i) for i in range(item.childCount())]

    def _on_expanded(self, item: QTreeWidgetItem):
        self._read(item)
        self._paint_item(item)

    def _on_chosen(self, item: QTreeWidgetItem, _column: int = 0):
        """A click: a folder unfolds or folds, a file opens."""
        if item.data(0, FOLDER_ROLE):
            item.setExpanded(not item.isExpanded())
        elif item.data(0, PATH_ROLE):
            self.file_requested.emit(item.data(0, PATH_ROLE))

    def _on_activated(self, item: QTreeWidgetItem, _column: int = 0):
        """Return on a file opens it; on a folder the tree's own keys fold it."""
        if not item.data(0, FOLDER_ROLE) and item.data(0, PATH_ROLE):
            self.file_requested.emit(item.data(0, PATH_ROLE))

    # ── Drawing ──────────────────────────────────────────────────────────────

    def _paint_item(self, item: QTreeWidgetItem):
        theme = themes.active_theme()
        if item.data(0, FOLDER_ROLE):
            name = "chevron-down" if item.isExpanded() else "chevron-right"
            item.setIcon(0, icon(name, theme["fg"]))
        elif item.data(0, PATH_ROLE):
            item.setIcon(0, icon("file", theme["fg"]))

    def paint_icons(self):
        """Draw the icons in the theme in force."""
        theme = themes.active_theme()
        self.open_button.setIcon(icon("folder", theme["fg-muted"]))
        self.refresh_button.setIcon(icon("refresh", theme["fg-muted"]))
        self.view_buttons[FOLDERS].setIcon(icon("folders", theme["fg-muted"]))
        self.view_buttons[STUDIES].setIcon(icon("list-tree", theme["fg-muted"]))
        for item in self._items():
            self._paint_item(item)
        self.studies.paint_icons()

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self.paint_icons()
        super().changeEvent(event)
