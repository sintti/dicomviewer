"""The Differences tab, and its ignore list (D5, SRS-078).

The bottom panel's tab that lists how the active slot's file differs from
another slot's, element by element. The window says which two files, and
what to do when a row is chosen; this module only shows the rows.
"""

from __future__ import annotations

from pydicom.tag import Tag
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QStackedWidget,
    QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.core.tag_diff import (
    A_ONLY, B_ONLY, CATEGORIES, CATEGORY_NAMES, CHANGED, DATES, KIND_TEXT, KINDS,
    META, SAME, UIDS, IgnoreList, Summary, parse_tag,
)
from dicomviewer.core.values import tag_str
from dicomviewer.platform import monospace_font
from dicomviewer.ui import theme as themes
from dicomviewer.ui.plain_text import plain_tooltip

#: The row's DiffRow.
ROW_ROLE = Qt.ItemDataRole.UserRole
#: Shown for the value of an element a file does not have.
MISSING = "—"
#: Values longer than this are cut in the cell; the tooltip has them whole.
CELL_LIMIT = 120

NOT_TWO = "Open a DICOM file in a second slot to compare tags."
#: The toggles' labels: the kinds, without the symbols the rows carry.
TOGGLE_TEXT = {CHANGED: "≠ Changed", A_ONLY: "A only", B_ONLY: "B only", SAME: "Same"}
#: Which kinds are listed at first: everything but Same.
SHOWN_AT_FIRST = (CHANGED, A_ONLY, B_ONLY)


def ignore_summary(ignore: IgnoreList, ignored: int) -> str:
    """"Ignoring UIDs, dates and times, file meta · 41 elements"."""
    names = {UIDS: "UIDs", DATES: "dates and times", META: "file meta",
             "private": "private elements", "pixels": "Pixel Data"}
    parts = [names[c] for c in CATEGORIES if c in ignore.categories]
    if ignore.tags:
        parts.append(f"{len(ignore.tags)} element{'' if len(ignore.tags) == 1 else 's'}")
    if not parts:
        return "Ignoring nothing"
    return f"Ignoring {', '.join(parts)} · {ignored} element{'' if ignored == 1 else 's'}"


class DiffTable(QTreeWidget):
    """The rows; Enter or a double-click asks for the element in full view."""

    #: The DiffRow made current.
    row_selected = Signal(object)
    #: Enter or a double-click on a DiffRow.
    row_activated = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(5)
        self.setHeaderLabels(["Difference", "Element", "Name", "A", "B"])
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setAccessibleName("Differences")
        header = self.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate((110, 220, 200, 240)):
            header.resizeSection(column, width)
        self.currentItemChanged.connect(
            lambda item, _old: item is not None and self.row_selected.emit(item.data(0, ROW_ROLE)))
        self.itemDoubleClicked.connect(
            lambda item, _column: self.row_activated.emit(item.data(0, ROW_ROLE)))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            item = self.currentItem()
            if item is not None:
                self.row_activated.emit(item.data(0, ROW_ROLE))
            return
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()              # the panel's: back to the slot
            return
        super().keyPressEvent(event)


class DiffView(QWidget):
    """The Differences tab's page, and the controls right of the tabs."""

    row_selected = Signal(object)
    row_activated = Signal(object)
    #: The other slot was chosen, by its letter.
    other_chosen = Signal(str)
    ignore_requested = Signal()
    export_requested = Signal()
    #: The rows shown changed in number.
    shown_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._summary: Summary | None = None
        self._ignore = IgnoreList()

        # Right of the tabs: "A compared with [B · vendor_b.dcm]".
        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.compared_with = QLabel("compared with")
        self.compared_with.setObjectName(themes.MUTED_TEXT)
        self.other_combo = QComboBox()
        self.other_combo.setAccessibleName("Compared with")
        self.other_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.other_combo.activated.connect(
            lambda i: self.other_chosen.emit(self.other_combo.itemData(i)))
        row.addWidget(self.compared_with)
        row.addWidget(self.other_combo)

        # The filter row.
        filters = QHBoxLayout()
        filters.setContentsMargins(8, 4, 8, 4)
        filters.setSpacing(4)
        self.toggles: dict[str, QToolButton] = {}
        for kind in KINDS:
            button = QToolButton()
            button.setCheckable(True)
            button.setChecked(kind in SHOWN_AT_FIRST)
            button.setAutoRaise(True)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.toggled.connect(lambda _on: self._fill())
            self.toggles[kind] = button
            filters.addWidget(button)
        filters.addStretch(1)
        self.ignore_label = QLabel()
        self.ignore_label.setObjectName(themes.MUTED_TEXT)
        filters.addWidget(self.ignore_label)
        self.ignore_button = QPushButton("Ignore list…")
        self.ignore_button.clicked.connect(self.ignore_requested)
        self.export_button = QPushButton("Export CSV")
        self.export_button.clicked.connect(self.export_requested)
        filters.addWidget(self.ignore_button)
        filters.addWidget(self.export_button)
        self.filter_row = QWidget()
        self.filter_row.setLayout(filters)

        self.table = DiffTable()
        self.table.row_selected.connect(self.row_selected)
        self.table.row_activated.connect(self.row_activated)
        self._mono = monospace_font(12)
        self.empty = QLabel(NOT_TWO)
        self.empty.setObjectName(themes.MUTED_TEXT)
        self.empty.setWordWrap(True)
        self.empty.setTextFormat(Qt.TextFormat.PlainText)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.empty.setContentsMargins(12, 10, 12, 10)
        self._stack = QStackedWidget()
        self._stack.addWidget(self.table)
        self._stack.addWidget(self.empty)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.filter_row)
        layout.addWidget(self._stack, stretch=1)
        self.setFocusProxy(self.table)
        self.show_nothing()

    # ── What is compared ─────────────────────────────────────────────────────

    def set_others(self, others: list[tuple[str, str]], current: str | None):
        """Offer *others*, (letter, file name) for each other slot with a
        DICOM file; *current* chosen."""
        self.other_combo.clear()
        for letter, name in others:
            self.other_combo.addItem(f"{letter} · {name}", letter)
        if current is not None:
            self.other_combo.setCurrentIndex(self.other_combo.findData(current))
        self.controls.setVisible(bool(others))

    def show_nothing(self, why: str = NOT_TWO):
        """No pair to compare: *why*, in place of the table."""
        self._summary = None
        self.table.clear()
        self.empty.setText(why)
        self._stack.setCurrentWidget(self.empty)
        self.filter_row.setEnabled(False)
        for kind, button in self.toggles.items():
            button.setText(TOGGLE_TEXT[kind])
        self.ignore_label.setText("")
        self.shown_changed.emit(0)

    def show_summary(self, summary: Summary, ignore: IgnoreList,
                     a_header: str, b_header: str):
        """List *summary*'s rows under columns headed *a_header* and
        *b_header*, "A · vendor_a.dcm" and "B · vendor_b.dcm"."""
        self._summary = summary
        self._ignore = ignore
        self.table.setHeaderLabels(["Difference", "Element", "Name", a_header, b_header])
        for kind, button in self.toggles.items():
            button.setText(f"{TOGGLE_TEXT[kind]} {summary.counts[kind]}")
            button.setAccessibleName(f"{TOGGLE_TEXT[kind].lstrip('≠ ')}: "
                                     f"{summary.counts[kind]}")
        self.ignore_label.setText(ignore_summary(ignore, summary.ignored))
        self.filter_row.setEnabled(True)
        self._fill()

    # ── The rows ─────────────────────────────────────────────────────────────

    def shown_kinds(self) -> set[str]:
        return {kind for kind, button in self.toggles.items() if button.isChecked()}

    def shown_rows(self) -> list:
        """The rows the toggles let through, in order."""
        if self._summary is None:
            return []
        kinds = self.shown_kinds()
        return [r for r in self._summary.rows if r.kind in kinds]

    def _fill(self):
        if self._summary is None:
            return
        current = self.table.currentItem()
        keep = current.data(0, ROW_ROLE).path if current is not None else None
        self.table.clear()
        rows = self.shown_rows()
        if not rows:
            differ = sum(self._summary.counts[k] for k in (CHANGED, A_ONLY, B_ONLY))
            if not differ and self._summary.ignored:
                n = self._summary.ignored
                text = (f"No differences outside the ignored elements. {n} element"
                        f"{' was' if n == 1 else 's were'} ignored; Ignore list… shows which.")
            elif not differ:
                text = "The two files hold the same elements and values."
            else:
                text = "The differences are hidden: turn on Changed, A only or B only."
            self.empty.setText(text)
            self._stack.setCurrentWidget(self.empty)
            self.shown_changed.emit(0)
            return
        self._stack.setCurrentWidget(self.table)
        muted = themes.color("fg-muted")
        items, restore = [], None
        for row in rows:
            texts = [KIND_TEXT[row.kind], row.location, row.name,
                     MISSING if row.a is None else _cut(row.a),
                     MISSING if row.b is None else _cut(row.b)]
            item = QTreeWidgetItem(texts)
            item.setData(0, ROW_ROLE, row)
            item.setFont(1, self._mono)
            for column, value in ((3, row.a), (4, row.b)):
                item.setFont(column, self._mono)
                if value is None:
                    item.setForeground(column, muted)
                    item.setToolTip(column, "Not in this file")
                else:
                    item.setToolTip(column, plain_tooltip(value))
            items.append(item)
            if row.path == keep:
                restore = item
        self.table.addTopLevelItems(items)
        if restore is not None:
            self.table.blockSignals(True)
            self.table.setCurrentItem(restore)
            self.table.blockSignals(False)
        self.shown_changed.emit(len(items))

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._fill()
        super().changeEvent(event)


def _cut(text: str) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= CELL_LIMIT else text[:CELL_LIMIT] + "…"


class IgnoreListDialog(QDialog):
    """The ignore list: categories with how many of the pair's elements each
    takes, and single elements by tag or keyword."""

    def __init__(self, ignore: IgnoreList, counts: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ignore List")
        counts = counts or {}
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Leave these out of every tag comparison:"))
        self.boxes: dict[str, QCheckBox] = {}
        for category in CATEGORIES:
            n = counts.get(category)
            text = CATEGORY_NAMES[category] + (f" ({n})" if n is not None else "")
            box = QCheckBox(text)
            box.setChecked(category in ignore.categories)
            self.boxes[category] = box
            layout.addWidget(box)
        n = counts.get("tags")
        layout.addWidget(QLabel("These elements, by tag (gggg,eeee) or keyword"
                                + (f" ({n}):" if n is not None else ":")))
        add_row = QHBoxLayout()
        self.tag_edit = QLineEdit()
        self.tag_edit.setPlaceholderText("(0008,0020) or StudyDate")
        self.tag_edit.setAccessibleName("Element to ignore")
        self.tag_edit.returnPressed.connect(self.add_from_edit)
        self.add_button = QPushButton("Add")
        self.add_button.clicked.connect(self.add_from_edit)
        add_row.addWidget(self.tag_edit, stretch=1)
        add_row.addWidget(self.add_button)
        layout.addLayout(add_row)
        self.error = QLabel()
        self.error.setObjectName(themes.MUTED_TEXT)
        layout.addWidget(self.error)
        self.chips = QWidget()
        self._chips_row = QHBoxLayout(self.chips)
        self._chips_row.setContentsMargins(0, 0, 0, 0)
        self._chips_row.setSpacing(4)
        self._chips_row.addStretch(1)
        layout.addWidget(self.chips)
        self._tags: list[int] = []
        for tag in ignore.tags:
            self.add_tag(tag)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_from_edit(self):
        tag = parse_tag(self.tag_edit.text())
        if tag is None:
            self.error.setText(f"“{self.tag_edit.text().strip()}” is not a tag or a keyword.")
            return
        self.error.setText("")
        self.tag_edit.clear()
        self.add_tag(tag)

    def add_tag(self, tag: int):
        """A chip for *tag*, removed by its ×."""
        if tag in self._tags:
            return
        self._tags.append(tag)
        chip = QToolButton()
        chip.setText(f"{tag_str(Tag(tag))}  ×")
        chip.setToolTip("Remove from the ignore list")
        chip.setAccessibleName(f"Remove {tag_str(Tag(tag))}")
        chip.setIconSize(QSize(0, 0))
        chip.clicked.connect(lambda _c=False, tag=tag, chip=chip: self.remove_tag(tag, chip))
        self._chips_row.insertWidget(self._chips_row.count() - 1, chip)

    def remove_tag(self, tag: int, chip: QWidget):
        if tag in self._tags:
            self._tags.remove(tag)
        self._chips_row.removeWidget(chip)
        chip.deleteLater()

    def chip_buttons(self) -> list[QToolButton]:
        """The chips, one for each element on the list, in its order."""
        return [self._chips_row.itemAt(i).widget() for i in range(self._chips_row.count() - 1)]

    def ignore_list(self) -> IgnoreList:
        return IgnoreList(frozenset(c for c, box in self.boxes.items() if box.isChecked()),
                          tuple(self._tags))

