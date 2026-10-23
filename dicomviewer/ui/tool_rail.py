"""The tool rail: the image tools in a narrow column beside the slots.

Redesign step 14. The first group holds the mouse tools, window/level, zoom,
pan and scroll, of which one is in force at a time and shown pressed. The
second holds what is done at once to the active slot's image: rotate, flip,
invert and reset. Each button names itself to a screen reader and says on
hover what it does. Step 15 docks it on either side of the slots; its edge
line and the pressed tool's accent line follow it, mirrored.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QFrame, QMenu, QToolButton, QVBoxLayout, QWidget

from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.image_panel import PAN, SCROLL, WINDOW, ZOOM

#: Design system sizes: ``size-tool-rail``, and a ``dv-tool`` button's height.
TOOL_RAIL_WIDTH = 44
TOOL_HEIGHT = 34

#: (tool, icon, name, what a drag does) for each mouse tool, in rail order.
MOUSE_TOOLS = (
    (WINDOW, "window-level", "Window/Level",
     "Drag right to widen the window, down to raise the level"),
    (ZOOM, "zoom", "Zoom", "Drag up to zoom in, down to zoom out; or use the wheel"),
    (PAN, "pan", "Pan", "Drag to move a zoomed image"),
    (SCROLL, "stack", "Scroll", "Drag up or down to step through the frames"),
)
#: Added to a tool's hint while it does not apply to the open file.
NOT_HERE = " (not for this file)"
#: (command, icon, name, what it does) for each one-off command.
COMMANDS = (
    ("rotate", "rotate", "Rotate", "Turn the image a quarter turn clockwise"),
    ("flip", "flip", "Flip", "Mirror the image left to right"),
    ("invert", "invert", "Invert", "Show the greys the other way round"),
    ("reset", "reset", "Reset", "Back to the image as opened"),
)


class ToolRail(QWidget):
    """A column of tool buttons; says which tool is chosen and what to do."""

    #: The mouse tool now in force: one of the image panel's tools.
    tool_chosen = Signal(str)
    #: A command for the active slot's image: rotate, flip, invert or reset.
    command = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.TOOL_RAIL)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(TOOL_RAIL_WIDTH)
        self.setAccessibleName("Tools")
        self.setProperty("side", "right")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.setSpacing(2)                        # space-2xs

        self.tool_actions: dict[str, QAction] = {}
        group = QActionGroup(self)
        group.setExclusive(True)
        for tool, icon_name, name, hint in MOUSE_TOOLS:
            action = QAction(name, self)
            action.setCheckable(True)
            action.setToolTip(f"{name}: {hint}")
            action.setData(icon_name)
            action.triggered.connect(lambda _checked, t=tool: self.set_tool(t))
            group.addAction(action)
            self.tool_actions[tool] = action
            layout.addWidget(self._button(action), alignment=Qt.AlignmentFlag.AlignHCenter)
        self.tool_actions[WINDOW].setChecked(True)
        # The window presets (D4): a right-click on window/level, or holding
        # it down, opens them; the window fills the menu as it opens.
        self.window_menu = QMenu("Window Presets", self)
        window_button = self.button_for(WINDOW)
        window_button.setMenu(self.window_menu)
        window_button.setPopupMode(QToolButton.ToolButtonPopupMode.DelayedPopup)
        window_button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        window_button.customContextMenuRequested.connect(lambda _at: window_button.showMenu())
        window_button.setAccessibleDescription(
            window_button.accessibleDescription() + ". Right-click or hold for presets")
        #: The tool last chosen, pressed again once it applies again.
        self.chosen = WINDOW

        self.separator = QFrame()
        self.separator.setObjectName(themes.TOOL_SEPARATOR)
        self.separator.setFixedSize(24, 1)
        layout.addSpacing(4)
        layout.addWidget(self.separator, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(4)

        self.command_actions: dict[str, QAction] = {}
        for name_id, icon_name, name, hint in COMMANDS:
            action = QAction(name, self)
            action.setToolTip(f"{name}: {hint}")
            action.setData(icon_name)
            action.triggered.connect(lambda _checked, c=name_id: self.command.emit(c))
            self.command_actions[name_id] = action
            layout.addWidget(self._button(action), alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self.paint_icons()

    @property
    def tool(self) -> str:
        """The mouse tool shown pressed."""
        return next(t for t, a in self.tool_actions.items() if a.isChecked())

    def set_tool(self, tool: str):
        """Press *tool*'s button, as choosing it would, and say so."""
        self.chosen = tool
        self._press(tool)

    def _press(self, tool: str):
        self.tool_actions[tool].setChecked(True)
        self.tool_chosen.emit(tool)

    def keep_usable(self):
        """Press the tool last chosen if it applies to the file, else Pan, so
        a greyed-out tool is never the one in force."""
        tool = self.chosen if self.tool_actions[self.chosen].isEnabled() else PAN
        if tool != self.tool:
            self._press(tool)

    def set_applicable(self, tool: str, applies: bool):
        """Offer *tool*, or grey it out where it does nothing for the file."""
        action = self.tool_actions[tool]
        action.setEnabled(applies)
        hint = action.toolTip().removesuffix(NOT_HERE)
        action.setToolTip(hint if applies else hint + NOT_HERE)

    @property
    def side(self) -> str:
        """The side of the slots the rail is docked on, "left" or "right"."""
        return self.property("side")

    def set_side(self, side: str):
        """Draw the rail for *side*: its line by the slots, the accent outside."""
        self.setProperty("side", side)
        for widget in (self, *self.buttons):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def button_for(self, tool: str) -> QToolButton:
        """The button of mouse tool *tool*."""
        action = self.tool_actions[tool]
        return next(b for b in self.buttons if b.defaultAction() is action)

    @property
    def buttons(self) -> list[QToolButton]:
        return self.findChildren(QToolButton, themes.TOOL_BUTTON)

    def _button(self, action: QAction) -> QToolButton:
        button = QToolButton()
        button.setObjectName(themes.TOOL_BUTTON)
        button.setDefaultAction(action)
        button.setFixedSize(TOOL_RAIL_WIDTH, TOOL_HEIGHT)
        button.setIconSize(QSize(16, 16))
        button.setAccessibleName(action.text())
        button.setAccessibleDescription(action.toolTip())
        return button

    def paint_icons(self):
        """Draw the icons in the theme in force: muted, and strong when on."""
        theme = themes.active_theme()
        for action in [*self.tool_actions.values(), *self.command_actions.values()]:
            drawn = icon(action.data(), theme["fg-muted"])
            pressed = icon(action.data(), theme["fg-strong"])
            for size in pressed.availableSizes():
                for mode in (drawn.Mode.Normal, drawn.Mode.Active):
                    drawn.addPixmap(pressed.pixmap(size), mode, drawn.State.On)
            action.setIcon(drawn)

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self.paint_icons()
        super().changeEvent(event)
