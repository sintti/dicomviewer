"""The tags panel: the tag tree under a ``Tags`` heading, beside the image.

Redesign step 7 put the panel to the right of the image, inside the viewer
area, ``size-tags-panel`` wide to begin with; the splitter between them still
moves. Step 8 lets it fold sideways: the panel has three states, open, a thin
rail, and hidden. The heading's fold button turns it into the rail, clicking
the rail opens it again, and the title bar's toggle hides it or brings it back
as it was. Step 9 moves the filter into it, under the heading: the field and
the ▲ ▼ match stepping sit in the panel they act on, and a filter that matches
nothing says so in place of the rows.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLabel, QSizePolicy, QSplitter,
    QToolButton,
    QVBoxLayout, QWidget,
)

from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon

#: Design system sizes: ``size-tags-panel``, ``size-tags-rail`` and the panel
#: heading's height.
TAGS_PANEL_WIDTH = 320
TAGS_RAIL_WIDTH = 30
TAGS_HEAD_HEIGHT = 32
#: Narrower than this the two-line rows say too little to be worth showing.
TAGS_PANEL_MIN_WIDTH = 220

OPEN, RAIL, HIDDEN = "open", "rail", "hidden"
STATES = (OPEN, RAIL, HIDDEN)
#: Where the state is remembered between sessions, and, while hidden, the state
#: the toggle brings back.
TAGS_STATE_SETTING = "tags_panel_state"
TAGS_SHOWN_SETTING = "tags_panel_shown"
#: The open panel's width, which the splitter does not keep for a hidden panel.
TAGS_WIDTH_SETTING = "tags_panel_width"


class TagsPanel(QWidget):
    """A heading, with its fold button, over *tree*."""

    #: The filter-cleared notice's Restore was pressed.
    restore_filter_requested = Signal()

    def __init__(self, tree: QWidget, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.TAGS_PANEL)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.tree = tree

        self.head = QFrame()
        self.head.setObjectName(themes.TAGS_PANEL_HEAD)
        self.head.setFixedHeight(TAGS_HEAD_HEIGHT)
        head = QHBoxLayout(self.head)
        head.setContentsMargins(12, 0, 2, 0)
        self.label = QLabel("TAGS")
        self.label.setObjectName(themes.TAGS_PANEL_LABEL)
        self.label.setAccessibleName("Tags")
        head.addWidget(self.label)
        head.addStretch(1)
        self.fold_button = QToolButton()
        self.fold_button.setFixedSize(28, 28)
        self.fold_button.setAutoRaise(True)
        self.fold_button.setToolTip("Fold the tags to a rail")
        self.fold_button.setAccessibleName("Fold to rail")
        head.addWidget(self.fold_button)
        self._paint_icons()

        # The window puts the filter field and its match stepping here.
        self.filter_bar = QFrame()
        self.filter_bar.setObjectName(themes.TAGS_FILTER)
        self.filter_row = QHBoxLayout(self.filter_bar)
        self.filter_row.setContentsMargins(12, 8, 8, 8)     # space-sm, space-md
        self.filter_row.setSpacing(4)

        # Under the filter, when a jump to a finding had to clear it (D1).
        self.filter_notice = QFrame()
        self.filter_notice.setObjectName(themes.TAGS_FILTER_NOTICE)
        notice = QHBoxLayout(self.filter_notice)
        notice.setContentsMargins(12, 4, 8, 4)
        notice.setSpacing(6)
        self.filter_notice_label = QLabel()
        self.filter_notice_label.setObjectName(themes.MUTED_TEXT)
        self.filter_notice_label.setTextFormat(Qt.TextFormat.PlainText)
        self.filter_notice_label.setWordWrap(True)
        notice.addWidget(self.filter_notice_label, stretch=1)
        self.restore_button = QToolButton()
        self.restore_button.setText("Restore")
        self.restore_button.setAutoRaise(True)
        self.restore_button.setToolTip("Put the filter back")
        self.restore_button.clicked.connect(self.restore_filter_requested)
        notice.addWidget(self.restore_button)
        self.filter_notice.hide()

        # Said in place of the rows when the filter leaves none.
        self.no_match = QLabel("No tags match")
        self.no_match.setObjectName(themes.MUTED_TEXT)
        self.no_match.setContentsMargins(12, 10, 12, 10)
        self.no_match.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.head)
        layout.addWidget(self.filter_bar)
        layout.addWidget(self.filter_notice)
        layout.addWidget(self.no_match)
        layout.addWidget(tree, stretch=1)

    def show_no_match(self, nothing: bool):
        """Say "No tags match" while a filter leaves no row to show."""
        self.no_match.setVisible(nothing)

    def show_filter_notice(self, cleared: str | None):
        """Say the filter *cleared* was taken off to show a tag; None hides it."""
        if cleared:
            self.filter_notice_label.setText(
                f"Filter \u201c{cleared}\u201d cleared to show this tag.")
        self.filter_notice.setVisible(bool(cleared))

    def _paint_icons(self):
        self.fold_button.setIcon(icon("chevrons-right", themes.active_theme()["fg-muted"]))

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._paint_icons()
        super().changeEvent(event)


class TagsRail(QAbstractButton):
    """The folded panel: a thin strip reading ``TAGS``, which opens it again."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.TAGS_RAIL)
        self.setFixedWidth(TAGS_RAIL_WIDTH)
        # The full height of the viewer: a button is fixed-height by default,
        # which would cap the whole row beside it.
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Open the tags")
        self.setAccessibleName("Open tags")

    def sizeHint(self) -> QSize:
        return QSize(TAGS_RAIL_WIDTH, 200)

    def keyPressEvent(self, event):
        # Left and Right switch files (step 5); a button would move focus.
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            event.ignore()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        color = themes.color
        theme = themes.active_theme()
        lit = self.underMouse() or self.isDown()
        p = QPainter(self)
        p.fillRect(self.rect(), color("hover") if lit else color("chrome-bg"))
        p.setPen(color("border"))
        p.drawLine(0, 0, 0, self.height())
        ink = theme["fg-strong"] if lit else theme["fg-muted"]
        icon("chevrons-left", ink).paint(
            p, QRect((self.width() - 16) // 2, 9, 16, 16))
        # The label reads top to bottom, as ``writing-mode: vertical-rl`` sets it.
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 110)
        p.setFont(font)
        p.setPen(color("fg-strong") if lit else color("fg-muted"))
        p.save()
        p.translate(self.width() / 2 + 4, 9 + 16 + 12)
        p.rotate(90)
        p.drawText(0, 0, "TAGS")
        p.restore()
        if self.hasFocus():
            p.setPen(color("accent"))
            p.drawRect(self.rect().adjusted(1, 1, -2, -2))
        p.end()


class TagsDock(QObject):
    """Moves the tags between open, rail and hidden, and says when it has."""

    #: The new state: one of :data:`STATES`.
    state_changed = Signal(str)
    #: Keyboard focus is in the tags as they are about to be hidden. Emitted
    #: before they go, so focus can be put somewhere chosen rather than on the
    #: next widget in the tab order, which may be a text field.
    focus_leaving = Signal()

    def __init__(self, panel: TagsPanel, rail: TagsRail, splitter: QSplitter,
                 parent=None):
        super().__init__(parent)
        self.panel = panel
        self.rail = rail
        self._splitter = splitter
        self._state = OPEN
        #: The panel's width when last open.
        self._width = 0
        #: The state is leaving the rail, whose width goes to the splitter.
        self._was_rail = False
        #: What the title bar toggle brings back: the last state that showed it.
        self._shown = OPEN
        panel.fold_button.clicked.connect(lambda: self.set_state(RAIL))
        rail.clicked.connect(lambda: self.set_state(OPEN))
        rail.hide()

    @property
    def state(self) -> str:
        return self._state

    @property
    def shown_state(self) -> str:
        """The state the title bar toggle brings back: open or rail."""
        return self._shown

    @property
    def panel_width(self) -> int:
        """The open panel's width: as it is, or as it was when last open."""
        if self.panel.isVisible():
            return self._splitter.sizes()[1]
        return self._width

    def restore(self, state: str, shown: str | None = None, width=None):
        """Put the tags as a previous session left them.

        *width* is the panel's open width then. A session that ended folded or
        hidden saved the splitter with the panel at nothing, so without it the
        panel would open at the design's width rather than the user's.
        """
        if shown in (OPEN, RAIL):
            self._shown = shown
        try:
            self._width = max(int(width), 0)
        except (TypeError, ValueError):
            pass
        self.set_state(state)

    @property
    def visible(self) -> bool:
        return self._state != HIDDEN

    def set_state(self, state: str):
        if state not in STATES:
            raise ValueError(f"not a tags panel state: {state!r}")
        if state == self._state:
            self._show(state)       # a restored splitter may disagree; no news
            return
        had_focus = self._holds_focus()
        if state == HIDDEN and had_focus:
            self.focus_leaving.emit()
        self._state = state
        if state != HIDDEN:
            self._shown = state
        self._show(state)
        if state == OPEN:
            if had_focus:
                self.panel.tree.setFocus(Qt.FocusReason.OtherFocusReason)
        elif state == RAIL and had_focus:
            self.rail.setFocus(Qt.FocusReason.OtherFocusReason)
        self.state_changed.emit(state)

    def _show(self, state: str):
        self._was_rail = self.rail.isVisible() and state != RAIL
        if self.panel.isVisible() and state != OPEN:
            # Kept, so the panel opens again as wide as it was.
            self._width = self._splitter.sizes()[1]
        self.panel.setVisible(state == OPEN)
        self.rail.setVisible(state == RAIL)
        if state == OPEN:
            self._keep_width()

    def toggle(self):
        """The title bar's toggle: hide the tags, or show them as they were."""
        self.set_state(self._shown if self._state == HIDDEN else HIDDEN)

    def reveal(self):
        """Open the panel, whatever its state: a search wants its results seen."""
        self.set_state(OPEN)

    def _holds_focus(self) -> bool:
        focus = self.panel.window().focusWidget() if self.panel.window() else None
        while focus is not None:
            if focus is self.panel or focus is self.rail:
                return True
            focus = focus.parentWidget()
        return False

    def _keep_width(self):
        """Give the panel back the width it had, or the design's if it had none.

        The room is the splitter's as it will be once the rail has gone: the
        layout has not caught up yet, so it is worked out here rather than
        read, and the image is sized once rather than twice.
        """
        width = self._width if self._width >= TAGS_PANEL_MIN_WIDTH else TAGS_PANEL_WIDTH
        sizes = self._splitter.sizes()
        if sizes[1] == width:
            return
        room = self._splitter.contentsRect().width() - self._splitter.handleWidth()
        if self._was_rail:
            room += TAGS_RAIL_WIDTH
        self._splitter.setSizes([max(room - width, 0), width])
