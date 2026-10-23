"""The bottom panel: tabs under the slots that describe the active slot (D1).

Shell region 9 of the improvements designs. Problems (the findings of
SRS-046) is its first tab; Bytes, Differences and Changes join it as their
designs are built. It always describes the active slot: what it is
describing is named at the right of its tab bar, before the current tab's own
controls, Maximise and Close.

Where it sits in the window is the window's business, in one method, so that
it can be moved without touching what is in it.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QStackedWidget, QTabBar, QToolButton,
    QVBoxLayout, QWidget,
)

from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon

#: Design sizes: the tab bar's height, and the panel's default and least
#: heights. At most MAX_SHARE of the window's height (the window applies it).
BAR_HEIGHT = 35
DEFAULT_HEIGHT = 260
MIN_HEIGHT = 120
MAX_SHARE = 0.7


class BottomPanel(QFrame):
    """A tab bar over a page per tab."""

    #: Close was pressed.
    close_requested = Signal()
    #: Maximise or Restore was pressed: whether it is now maximised.
    maximise_toggled = Signal(bool)
    #: Esc inside the panel: focus goes back to the slot, the panel stays.
    escape_pressed = Signal()
    #: The current tab, by key.
    tab_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.BOTTOM_PANEL)
        self.setAccessibleName("Panel")
        self.setMinimumHeight(MIN_HEIGHT)
        self._keys: list[str] = []
        self._badges: dict[str, QLabel] = {}
        self._controls: dict[str, QWidget] = {}
        self._maximised = False

        bar = QFrame()
        bar.setObjectName(themes.BOTTOM_PANEL_BAR)
        bar.setFixedHeight(BAR_HEIGHT)
        row = QHBoxLayout(bar)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(4)
        self.tabs = QTabBar()
        self.tabs.setObjectName(themes.BOTTOM_PANEL_TABS)
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.tabs.currentChanged.connect(self._on_current_changed)
        row.addWidget(self.tabs)
        row.addStretch(1)
        # What the panel describes: "Slot A · rnfl_od.dcm".
        self.context = QLabel()
        self.context.setObjectName(themes.MUTED_TEXT)
        self.context.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.context)
        # The current tab's controls, then the panel's own.
        self._controls_row = QHBoxLayout()
        self._controls_row.setContentsMargins(8, 0, 4, 0)
        self._controls_row.setSpacing(4)
        row.addLayout(self._controls_row)
        self.maximise_button = self._button("Maximise panel")
        self.maximise_button.clicked.connect(lambda: self.set_maximised(not self._maximised))
        row.addWidget(self.maximise_button)
        self.close_button = self._button("Close panel")
        self.close_button.clicked.connect(self.close_requested)
        row.addWidget(self.close_button)

        self.pages = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(bar)
        layout.addWidget(self.pages, stretch=1)
        self._paint_icons()

    @staticmethod
    def _button(name: str) -> QToolButton:
        button = QToolButton()
        button.setAutoRaise(True)
        button.setFixedSize(26, 26)
        button.setIconSize(QSize(16, 16))
        button.setToolTip(name)
        button.setAccessibleName(name)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return button

    # ── Tabs ──────────────────────────────────────────────────────────────────

    def add_tab(self, key: str, title: str, page: QWidget,
                controls: QWidget | None = None) -> int:
        """Add the tab *key*, named *title* (shown in capitals), showing *page*."""
        index = self.tabs.addTab(title.upper())
        self.tabs.setTabToolTip(index, title)
        self.pages.addWidget(page)
        self._keys.append(key)
        badge = QLabel()
        badge.setObjectName(themes.TAB_BADGE)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedHeight(14)
        badge.setParent(self.tabs)
        badge.hide()                # added to the tab once it has a count
        self._badges[key] = badge
        if controls is not None:
            self._controls_row.addWidget(controls)
            controls.setVisible(index == self.tabs.currentIndex())
            self._controls[key] = controls
        return index

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(self._keys)

    @property
    def current(self) -> str:
        index = self.tabs.currentIndex()
        return self._keys[index] if 0 <= index < len(self._keys) else ""

    def set_current(self, key: str):
        if key in self._keys:
            self.tabs.setCurrentIndex(self._keys.index(key))

    def page(self, key: str) -> QWidget:
        return self.pages.widget(self._keys.index(key))

    def set_badge(self, key: str, count: int):
        """Show *count* after the tab's name; nothing when there is none."""
        badge = self._badges[key]
        badge.setText(str(count) if count else "")
        badge.adjustSize()
        # A tab keeps room for its button even while it is hidden, so a tab
        # with no count has no button at all; the tab is laid out again.
        index = self._keys.index(key)
        self.tabs.setTabButton(index, QTabBar.ButtonPosition.RightSide,
                               badge if count else None)
        badge.setVisible(bool(count))
        self.tabs.setTabText(index, self.tabs.tabText(index))

    def badge(self, key: str) -> str:
        badge = self._badges[key]
        return badge.text() if not badge.isHidden() else ""

    def set_context(self, text: str):
        self.context.setText(text)

    def _on_current_changed(self, index: int):
        self.pages.setCurrentIndex(index)
        for key, controls in self._controls.items():
            controls.setVisible(self._keys.index(key) == index)
        if 0 <= index < len(self._keys):
            self.tab_changed.emit(self._keys[index])

    # ── Maximise ──────────────────────────────────────────────────────────────

    @property
    def maximised(self) -> bool:
        return self._maximised

    def set_maximised(self, maximised: bool):
        if maximised == self._maximised:
            return
        self._maximised = maximised
        self._paint_icons()
        self.maximise_toggled.emit(maximised)

    def _paint_icons(self):
        ink = themes.active_theme()["fg-muted"]
        name = "Restore panel size" if self._maximised else "Maximise panel"
        self.maximise_button.setIcon(icon("chevron-down" if self._maximised else "chevron-up", ink))
        self.maximise_button.setToolTip(name)
        self.maximise_button.setAccessibleName(name)
        self.close_button.setIcon(icon("close", ink))

    # ── Keys and theme ────────────────────────────────────────────────────────

    def focus_page(self):
        """Put focus in the current tab's page."""
        page = self.pages.currentWidget()
        if page is not None:
            target = page.focusProxy() or page
            target.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.escape_pressed.emit()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._paint_icons()
        super().changeEvent(event)
