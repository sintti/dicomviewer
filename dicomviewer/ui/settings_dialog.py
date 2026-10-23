"""The Settings window (design D2): every setting, by category, searchable.

One non-modal window. A search box over a list of categories and a page of
rows; each row a setting's label, its description and its control. Changes
apply at once: there is no OK or Apply, and Close only closes.

The window knows nothing of where settings are kept. It is given
:class:`Category` objects whose :class:`Row` entries read and write through
callables, so the application decides what each one does (writes the store,
switches the theme) and the window only shows it. A row whose value differs
from its default says so in three ways: an accent bar, the default in words,
and a Reset button. A row an environment variable decides for the session
is shown locked, with the variable's name.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QRadioButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget,
)

from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon

#: Control kinds.
CHECK, RADIO, COMBO, SPIN, BUTTON = "check", "radio", "combo", "spin", "button"
#: Design sizes.
DIALOG_SIZE = QSize(860, 600)
#: As small as it goes: the categories, and a page a row fits across.
MINIMUM_SIZE = QSize(700, 440)
CATEGORY_WIDTH = 200
CONTROL_WIDTH = 220


@dataclass
class Row:
    """One setting, as the window shows it."""

    #: Stable name, for the tests and the accessible tree.
    key: str
    label: str
    description: str
    control: str
    #: For RADIO and COMBO: (value, words) pairs.
    choices: tuple = ()
    #: For SPIN: the range and the unit shown after the number.
    minimum: int = 0
    maximum: int = 100
    unit: str = ""
    #: The value now, and what changing it does. Not for BUTTON.
    get: Callable[[], object] | None = None
    set: Callable[[object], None] | None = None
    #: The default value, for the bar, Reset and Restore defaults.
    default: object = None
    #: For BUTTON: its words and what it does.
    action: Callable[[], None] | None = None
    #: The environment variable deciding it for this session, or None.
    locked_by: Callable[[], str | None] = field(default=lambda: None)

    def words(self, value) -> str:
        """*value* as the row would say it."""
        if self.control == CHECK:
            return "On" if value else "Off"
        if self.control == SPIN:
            return f"{value} {self.unit}".strip()
        for choice, text in self.choices:
            if choice == value:
                return text
        return str(value)

    def changed(self) -> bool:
        return self.control != BUTTON and self.get() != self.default

    def matches(self, text: str) -> bool:
        return text in self.label.lower() or text in self.description.lower()


@dataclass
class Category:
    name: str
    rows: list[Row]
    #: One line beside the title, when what it sets cannot reach what is
    #: already on screen.
    scope: str = ""


class WrappedLabel(QLabel):
    """A word-wrapped label that asks for the height its text needs at the
    width it is given, so the row under it grows with it."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def setText(self, text: str):
        super().setText(text)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        width = self.width() if self.width() > 0 else self.sizeHint().width()
        height = self.heightForWidth(width)
        if height > 0 and height != self.minimumHeight():
            self.setMinimumHeight(height)


class SettingRow(QFrame):
    """A row: the label and description at the left, the control at the right."""

    def __init__(self, row: Row, parent=None):
        super().__init__(parent)
        self.row = row
        self.setObjectName(themes.SETTINGS_ROW)
        self.setAccessibleName(row.label)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 4, 10)
        layout.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(2)
        self.label = WrappedLabel(row.label)
        self.label.setObjectName(themes.SETTINGS_LABEL)
        self.description = WrappedLabel()
        self.description.setObjectName(themes.SETTINGS_DESCRIPTION)
        words.addWidget(self.label)
        words.addWidget(self.description)
        layout.addLayout(words, stretch=1)

        side = QHBoxLayout()
        side.setSpacing(4)
        self.control = self._make_control()
        holder = QWidget()
        holder.setFixedWidth(CONTROL_WIDTH)
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.addWidget(self.control)
        holder_layout.addStretch(1)
        side.addWidget(holder)
        self.reset_button = QToolButton()
        self.reset_button.setAutoRaise(True)
        self.reset_button.setFixedSize(24, 24)
        self.reset_button.setToolTip(f"Reset {row.label} to default")
        self.reset_button.setAccessibleName(f"Reset {row.label} to default")
        self.reset_button.clicked.connect(self.reset)
        self.lock = QLabel()
        self.lock.setFixedSize(24, 24)
        self.lock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lock.setAccessibleName("Set for this session by an environment variable")
        side.addWidget(self.reset_button)
        side.addWidget(self.lock)
        layout.addLayout(side)
        self.label.setBuddy(self._focus_target())
        self._paint_icons()
        self.refresh()

    # ── The control ───────────────────────────────────────────────────────────

    def _make_control(self) -> QWidget:
        row = self.row
        if row.control == CHECK:
            box = QCheckBox()
            box.setAccessibleName(row.label)
            box.toggled.connect(lambda on: self._write(bool(on)))
            return box
        if row.control == RADIO:
            box = QWidget()
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(2)
            self._group = QButtonGroup(box)
            self._radios = {}
            for value, text in row.choices:
                radio = QRadioButton(text)
                radio.setAccessibleName(f"{row.label}: {text}")
                radio.toggled.connect(lambda on, value=value: on and self._write(value))
                self._group.addButton(radio)
                self._radios[value] = radio
                column.addWidget(radio)
            return box
        if row.control == COMBO:
            combo = QComboBox()
            combo.setAccessibleName(row.label)
            for value, text in row.choices:
                combo.addItem(text, value)
            combo.activated.connect(lambda index: self._write(combo.itemData(index)))
            return combo
        if row.control == SPIN:
            spin = QSpinBox()
            spin.setAccessibleName(row.label)
            spin.setRange(row.minimum, row.maximum)
            if row.unit:
                spin.setSuffix(f" {row.unit}")
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda value: self._write(int(value)))
            return spin
        button = QPushButton(row.label)
        button.setAccessibleName(row.label)
        button.setAutoDefault(False)
        button.clicked.connect(lambda: row.action())
        return button

    def _focus_target(self) -> QWidget:
        if self.row.control == RADIO:
            return next(iter(self._radios.values()))
        return self.control

    def value_widgets(self) -> list[QWidget]:
        return list(self._radios.values()) if self.row.control == RADIO else [self.control]

    def _write(self, value):
        if self._refreshing or self.row.set is None:
            return
        if value != self.row.get():
            self.row.set(value)
        self.refresh()

    _refreshing = False

    # ── State ─────────────────────────────────────────────────────────────────

    @property
    def locked_by(self) -> str | None:
        return self.row.locked_by()

    def refresh(self):
        """Show the value as it is now, and whether it is the default."""
        row = self.row
        self._refreshing = True
        try:
            if row.control != BUTTON:
                value = row.get()
                if row.control == CHECK:
                    self.control.setChecked(bool(value))
                elif row.control == RADIO:
                    if value in self._radios:
                        self._radios[value].setChecked(True)
                elif row.control == COMBO:
                    self.control.setCurrentIndex(max(self.control.findData(value), 0))
                elif row.control == SPIN:
                    self.control.setValue(int(value))
        finally:
            self._refreshing = False
        variable = self.locked_by
        changed = row.changed()
        self.control.setEnabled(variable is None)
        self.lock.setVisible(variable is not None)
        self.reset_button.setVisible(changed and variable is None)
        text = row.description
        if variable is not None:
            text = (f"Set by {variable} for this session. Your choice applies "
                    "when it is not set.")
        elif changed:
            text = f"{text} Changed from the default. Default: {row.words(row.default)}."
        self.description.setText(text.strip())
        if self.property("changed") != changed:
            self.setProperty("changed", changed)
            self.style().unpolish(self)
            self.style().polish(self)

    def reset(self):
        if self.row.control != BUTTON and self.locked_by is None:
            self.row.set(self.row.default)
            self.refresh()

    def _paint_icons(self):
        theme = themes.active_theme()
        self.reset_button.setIcon(icon("reset", theme["fg"]))
        self.lock.setPixmap(icon("lock", theme["fg-muted"]).pixmap(16, 16))

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._paint_icons()
        super().changeEvent(event)


class CategoryItem(QWidget):
    """A category in the list: its name, and "1 changed" beside it."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 10, 0)
        self.name = QLabel(name)
        self.count = QLabel()
        self.count.setObjectName(themes.MUTED_TEXT)
        layout.addWidget(self.name)
        layout.addStretch(1)
        layout.addWidget(self.count)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def show_changed(self, count: int):
        self.count.setText(f"{count} changed" if count else "")


class SettingsDialog(QDialog):
    """The Settings window."""

    def __init__(self, categories: list[Category], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setObjectName(themes.SETTINGS_DIALOG)
        self.setModal(False)
        self.setMinimumSize(MINIMUM_SIZE)
        self.resize(DIALOG_SIZE)
        self.categories = [c for c in categories if c.rows]
        self.rows: dict[str, SettingRow] = {}
        self._pages: list[QWidget] = []
        self._page_rows: list[list[SettingRow]] = []
        #: The category chosen before a search, to go back to when it clears.
        self._before_search = 0

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search settings")
        self.search.setAccessibleName("Search settings")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search)

        self.list = QListWidget()
        self.list.setObjectName(themes.SETTINGS_CATEGORIES)
        self.list.setFixedWidth(CATEGORY_WIDTH)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setAccessibleName("Categories")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.pages = QStackedWidget()
        self._items: list[CategoryItem] = []
        for category in self.categories:
            item = QListWidgetItem()
            item.setSizeHint(QSize(CATEGORY_WIDTH, 30))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, category.name)
            self.list.addItem(item)
            widget = CategoryItem(category.name)
            self.list.setItemWidget(item, widget)
            self._items.append(widget)
            self.pages.addWidget(self._make_page(category))
        self.no_match = QLabel()
        self.no_match.setObjectName(themes.MUTED_TEXT)
        self.no_match.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.no_match.setContentsMargins(24, 20, 24, 20)
        self.no_match.setTextFormat(Qt.TextFormat.PlainText)
        self.pages.addWidget(self.no_match)
        self.list.currentRowChanged.connect(self._on_category)

        self.restore_button = QPushButton()
        self.restore_button.clicked.connect(self.restore_defaults)
        self.close_button = QPushButton("Close")
        self.close_button.setDefault(True)
        self.close_button.setAutoDefault(False)
        self.restore_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.close)

        top = QFrame()
        top.setObjectName(themes.SETTINGS_SEARCH)
        top_row = QHBoxLayout(top)
        top_row.setContentsMargins(12, 10, 12, 10)
        top_row.addWidget(self.search)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self.list)
        body.addWidget(self.pages, stretch=1)
        footer = QFrame()
        footer.setObjectName(themes.SETTINGS_FOOTER)
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(12, 10, 12, 10)
        footer_row.addWidget(self.restore_button)
        footer_row.addStretch(1)
        footer_row.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(top)
        layout.addLayout(body, stretch=1)
        layout.addWidget(footer)
        # Search, the list, the page, the footer.
        QWidget.setTabOrder(self.search, self.list)
        self.list.setCurrentRow(0)
        self.refresh()

    def _make_page(self, category: Category) -> QWidget:
        page = QWidget()
        page.setObjectName(themes.SETTINGS_PAGE)
        column = QVBoxLayout(page)
        column.setContentsMargins(20, 16, 16, 16)
        column.setSpacing(0)
        head = QHBoxLayout()
        title = QLabel(category.name)
        title.setObjectName(themes.SETTINGS_TITLE)
        head.addWidget(title)
        if category.scope:
            scope = QLabel(category.scope)
            scope.setObjectName(themes.MUTED_TEXT)
            head.addSpacing(12)
            head.addWidget(scope)
        head.addStretch(1)
        column.addLayout(head)
        column.addSpacing(10)
        rows = []
        for row in category.rows:
            widget = SettingRow(row)
            self.rows[row.key] = widget
            rows.append(widget)
            column.addWidget(widget)
        column.addStretch(1)
        self._page_rows.append(rows)
        scroll = QScrollArea()
        scroll.setObjectName(themes.SETTINGS_PAGE)
        scroll.setWidgetResizable(True)
        # The rows wrap their words to the width there is, never scroll across.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pages.append(scroll)
        return scroll

    # ── Navigation and search ─────────────────────────────────────────────────

    @property
    def current_category(self) -> Category | None:
        index = self.list.currentRow()
        return self.categories[index] if 0 <= index < len(self.categories) else None

    def show_category(self, name: str):
        for index, category in enumerate(self.categories):
            if category.name == name:
                self.list.setCurrentRow(index)

    def _on_category(self, index: int):
        if 0 <= index < len(self.categories):
            self.pages.setCurrentIndex(index)
            self.restore_button.setText(f"Restore {self.categories[index].name} defaults")
            self.restore_button.setEnabled(True)
            if not self.search.text().strip():
                self._before_search = index

    def _on_search(self, text: str):
        text = text.strip().lower()
        shown = []
        for index, (category, rows) in enumerate(zip(self.categories, self._page_rows)):
            hits = [w for w in rows if not text or w.row.matches(text)]
            for widget in rows:
                widget.setVisible(widget in hits)
            self.list.item(index).setHidden(not hits)
            if hits:
                shown.append(index)
        if not text:
            self.list.setCurrentRow(self._before_search)
            self._on_category(self._before_search)
            return
        if not shown:
            self.no_match.setText(f"No settings match “{self.search.text().strip()}”.")
            self.pages.setCurrentWidget(self.no_match)
            self.list.setCurrentRow(-1)
            self.restore_button.setEnabled(False)
            return
        if self.list.currentRow() not in shown:
            self.list.setCurrentRow(shown[0])
        self._on_category(self.list.currentRow())

    def visible_categories(self) -> list[str]:
        return [c.name for i, c in enumerate(self.categories)
                if not self.list.item(i).isHidden()]

    # ── State ─────────────────────────────────────────────────────────────────

    def refresh(self):
        """Every row as the settings now are, and the changed counts."""
        for rows, item in zip(self._page_rows, self._items):
            for widget in rows:
                widget.refresh()
            item.show_changed(sum(w.row.changed() for w in rows))

    def restore_defaults(self):
        """The footer's Restore: the current category's settings to default."""
        index = self.list.currentRow()
        if not 0 <= index < len(self._page_rows):
            return
        for widget in self._page_rows[index]:
            widget.reset()
        self.refresh()

    def open_at_search(self):
        """Shown, raised, and the search focused, as on each opening."""
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus(Qt.FocusReason.OtherFocusReason)
        self.search.selectAll()
