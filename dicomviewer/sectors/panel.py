"""The Sector Analysis tab: one card per layout found, and edits written back.

Each card (D8, SRS-081) has a header naming the layout, what it measures and
the eye; the figure; a table of every value with its full name; and a footer
saying where the values came from. Topcon's RNFL-12 and Macula-6 can be
edited from the figure or the table; an ETDRS grid from a structured report
is read-only.
"""

import copy
import math

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QInputDialog, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.core.values import NA_VALUE, is_na, parse_sector_value
from dicomviewer.diagnostics import get_logger
from dicomviewer.editing import editing_enabled
from dicomviewer.sectors.detection import SectorData
from dicomviewer.sectors.layouts import ETDRS_9, LEFT, RIGHT, nasal_on_right
from dicomviewer.sectors.payload import (
    decode_payload, encode_payload, stored_sector_value,
)
from dicomviewer.sectors.readouts import (
    LOOKED_FOR, MACULA, READ_ONLY, RNFL, Readout, find_readouts,
)
from dicomviewer.sectors.tags import SECTOR_PAYLOAD, SECTOR_SEQUENCE
from dicomviewer.sectors.widgets import (
    Macula6Widget, RNFL12Widget, SectorFigure, SectorWheel,
)
from dicomviewer.ui import theme as themes
from dicomviewer.ui.plain_text import plain_label, plain_tooltip
from dicomviewer.ui.theme import SECTOR_NOTE, VIEWPORT

log = get_logger(__name__)

#: Cards side by side from this panel width; one column below it.
TWO_COLUMNS = 900
#: A card this wide has its table beside the figure, else under it.
TABLE_BESIDE = 520
#: Below this width the eye badge says only "OD" or "OS".
SHORT_EYE = 360

_EYE_TEXT = {RIGHT: ("OD · right eye", "OD", "right eye"),
             LEFT: ("OS · left eye", "OS", "left eye")}
NO_EYE = "Eye not recorded"


class _Figure(QWidget):
    """A card's figure on the viewport surface, and its caption under it."""

    def __init__(self, figure: SectorFigure):
        super().__init__()
        self.setObjectName(VIEWPORT)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        figure.set_framed(True)
        figure.setMinimumSize(200, 200)
        layout.addWidget(figure, stretch=1)
        self.caption = plain_label()
        self.caption.setObjectName(SECTOR_NOTE)
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setWordWrap(True)
        layout.addWidget(self.caption)

    def sizeHint(self):
        return QSize(280, 300)


class SectorCard(QFrame):
    """One layout's header, figure, values table and footer."""

    #: A value's table cell was double-clicked: its index.
    value_activated = Signal(int)

    def __init__(self, figure: SectorFigure, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.SECTOR_CARD)
        self.figure = figure
        self.readout: Readout | None = None

        head = QFrame()
        head.setObjectName(themes.SECTOR_CARD_HEAD)
        row = QHBoxLayout(head)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)
        self.title = plain_label()
        self.title.setObjectName(themes.SECTOR_CARD_TITLE)
        self.quantity = plain_label()
        self.quantity.setObjectName(themes.MUTED_TEXT)
        self.eye = plain_label()
        self.eye.setObjectName(themes.SECTOR_EYE)
        row.addWidget(self.title)
        row.addWidget(self.quantity)
        row.addStretch(1)
        row.addWidget(self.eye)

        self.figure_area = _Figure(figure)
        self.caption = self.figure_area.caption
        self.table = QTableWidget(0, 2)
        self.table.setObjectName(themes.SECTOR_TABLE)
        self.table.setHorizontalHeaderLabels(["Subfield", "Value"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAccessibleName("Sector values")
        self.table.itemDoubleClicked.connect(self._on_double_click)

        self.body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        self.body.addWidget(self.figure_area, stretch=3)
        self.body.addWidget(self.table, stretch=2)

        self.footer = plain_label()
        self.footer.setObjectName(themes.SECTOR_CARD_FOOT)
        self.footer.setWordWrap(True)
        self.footer.setContentsMargins(10, 4, 10, 6)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(head)
        layout.addLayout(self.body)
        layout.addWidget(self.footer)
        figure.changed.connect(self._show_values)
        self._arrange()

    # ── What it shows ────────────────────────────────────────────────────────

    def show_readout(self, readout: Readout):
        self.readout = readout
        layout = readout.layout
        self.title.setText(layout.title)
        self.quantity.setText(f"{readout.quantity} · {readout.unit}")
        right = nasal_on_right(layout, readout.eye)
        self.figure.set_mirrored(not right)
        eye = _EYE_TEXT.get(readout.eye)
        self.figure.setAccessibleName(
            f"{layout.title}, {eye[2] if eye else 'eye not recorded'}, "
            f"nasal on the {'right' if right else 'left'}")
        self.figure.setToolTip("" if readout.writable else READ_ONLY)
        footer = [part for part in (layout.size_text, readout.source) if part]
        self.footer.setText(" · ".join(footer))
        self._show_values()
        self._arrange()

    def clear(self):
        self.readout = None
        self.table.setRowCount(0)

    def _show_values(self):
        """The table: every value the figure shows, then the summary."""
        readout = self.readout
        if readout is None:
            self.table.setRowCount(0)
            return
        layout = self.figure.layout_def
        rows = [(layout.names[i] if i < len(layout.names) else self.figure.sector_label(i),
                 self.figure.value(i)) for i in range(self.figure.N)]
        self.table.setRowCount(len(rows) + len(readout.summary))
        tip = "" if readout.writable else READ_ONLY
        for row, (name, value) in enumerate(rows):
            text = layout.format(value)
            if text and not is_na(value):
                text = f"{text} {readout.unit}"
            self._set_row(row, name, text or "n/a", tip)
        for offset, (name, text) in enumerate(readout.summary):
            self._set_row(len(rows) + offset, name, text, "")

    def _set_row(self, row: int, name: str, value: str, tip: str):
        for column, text in enumerate((name, value)):
            item = QTableWidgetItem(text)
            item.setToolTip(plain_tooltip(tip or text))
            if column == 1:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, column, item)

    def _on_double_click(self, item):
        if item is not None and item.row() < self.figure.N:
            self.value_activated.emit(item.row())

    # ── Arrangement ──────────────────────────────────────────────────────────

    def _arrange(self):
        width = self.width()
        self.body.setDirection(QBoxLayout.Direction.LeftToRight if width >= TABLE_BESIDE
                               else QBoxLayout.Direction.TopToBottom)
        eye = _EYE_TEXT.get(self.readout.eye) if self.readout is not None else None
        self.eye.setText((eye[1] if width < SHORT_EYE else eye[0]) if eye else NO_EYE)
        self.eye.setToolTip(eye[0] if eye else NO_EYE)
        stacked = width < TABLE_BESIDE
        self.figure_area.setMinimumHeight(
            int(min(max(width * (1.0 if stacked else 0.62), 240), 480)))
        rows = self.table.rowCount()
        self.table.setMinimumHeight(
            min(rows, 14) * self.table.verticalHeader().defaultSectionSize()
            + self.table.horizontalHeader().height() + 4 if stacked else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()


class SectorPanel(QWidget):
    """The cards of the Sector Analysis tab, and in-place sector editing."""

    # Emitted whenever a sector value is saved, with the payload element it changed.
    data_modified = Signal(object)

    def __init__(self, parent=None, editable: bool = True):
        super().__init__(parent)
        self._dataset = None
        # Whether a sector click offers to change the value behind it. The
        # figures themselves stay readable either way -- this panel's first
        # job is showing the numbers, and only its second is correcting them.
        self._editable = editable
        #: The last edit, for the history (D7): the payload's value before it,
        #: the sector's name, and the sector's value before and after.
        self.last_edit: tuple | None = None
        # What each Topcon figure shows and where it came from, so a click
        # knows where to write back.
        self._macula: SectorData | None = None
        self._rnfl: SectorData | None = None
        #: The cards shown, in order.
        self.cards: list[SectorCard] = []
        self._report_cards: list[SectorCard] = []
        self._columns = 0
        self._setup_ui()

    def _setup_ui(self):
        # The figures are drawn in light ink, like the image is, so they sit
        # on the same black surface in either theme.
        self.setObjectName(VIEWPORT)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        self.empty = plain_label()
        self.empty.setObjectName(themes.VIEWPORT_TEXT)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        root.addWidget(self.empty)

        self._grid = QGridLayout()
        self._grid.setSpacing(10)
        root.addLayout(self._grid)
        root.addStretch(1)

        self._rnfl_widget = RNFL12Widget()
        self._rnfl_card = SectorCard(self._rnfl_widget, self)
        self._rnfl_info = self._rnfl_card.caption
        self._macula_widget = Macula6Widget()
        self._macula_card = SectorCard(self._macula_widget, self)
        self._macula_info = self._macula_card.caption
        for widget in (self._rnfl_widget, self._macula_widget):
            widget.set_editable(self._editable)

        # Connected in either mode: a figure that is not editable does not
        # emit, and _edit_sector refuses for itself, so the mode can be
        # switched without rewiring.
        self._rnfl_widget.sector_clicked.connect(self._on_rnfl_sector_clicked)
        self._macula_widget.sector_clicked.connect(self._on_macula_sector_clicked)
        self._rnfl_card.value_activated.connect(self._on_rnfl_sector_clicked)
        self._macula_card.value_activated.connect(self._on_macula_sector_clicked)
        self._place([])

    def set_editable(self, editable: bool):
        """Whether clicking a sector offers to change the value behind it."""
        self._editable = editable
        self._rnfl_widget.set_editable(editable)
        self._macula_widget.set_editable(editable)

    # ── The cards ────────────────────────────────────────────────────────────

    def _place(self, cards: list[SectorCard]):
        """Lay *cards* out, two columns when the panel is wide."""
        for card in (self._rnfl_card, self._macula_card, *self._report_cards):
            self._grid.removeWidget(card)
            card.setVisible(card in cards)
        self.cards = cards
        columns = self._columns_for(cards)
        self._columns = columns
        for index, card in enumerate(cards):
            self._grid.addWidget(card, index // columns, index % columns)
        for column in range(2):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        self.empty.setVisible(not cards and self._dataset is not None)

    def _columns_for(self, cards) -> int:
        return 2 if self.width() >= TWO_COLUMNS and len(cards) > 1 else 1

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._columns_for(self.cards) != self._columns:
            self._place(self.cards)

    def clear(self):
        """Empty every figure and forget the dataset."""
        self._dataset = None
        self._rnfl_widget.clear()
        self._macula_widget.clear()
        self._rnfl_info.setText("")
        self._macula_info.setText("")
        self._rnfl_card.clear()
        self._macula_card.clear()
        for card in self._report_cards:
            # Still the panel's child, so Qt deletes it, on this thread: a
            # card and its figure refer to each other, and Python collecting
            # such a pair may do it on any thread.
            self._grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self._report_cards = []
        # What each figure shows and where in the dataset it came from.
        self._macula: SectorData | None = None
        self._rnfl: SectorData | None = None
        self._place([])

    def reload(self) -> bool:
        """Detect the figures again from the dataset, after it was edited elsewhere."""
        if self._dataset is None:
            return False
        return self.load_dataset(self._dataset)

    def load_dataset(self, ds) -> bool:
        """A card for each layout ds has values for. True if any was found."""
        self.clear()
        self._dataset = ds
        self.empty.setText(LOOKED_FOR)
        cards = []
        for readout in find_readouts(ds):
            if readout.key == RNFL:
                card, widget = self._rnfl_card, self._rnfl_widget
                widget.set_sector_labels(readout.data.labels)
                self._rnfl = readout.data
            elif readout.key == MACULA:
                card, widget = self._macula_card, self._macula_widget
                self._macula = readout.data
            else:
                widget = SectorFigure(ETDRS_9)
                widget.set_editable(False)
                card = SectorCard(widget, self)
                self._report_cards.append(card)
            card.show_readout(readout)
            widget.set_values(readout.values)
            widget.set_total(readout.total)
            card.caption.setText(readout.caption)
            card.caption.setVisible(bool(readout.caption))
            cards.append(card)
        self._place(cards)
        return bool(cards)

    # ── Sector click → edit → save ────────────────────────────────────────────

    def _on_rnfl_sector_clicked(self, i: int):
        self._edit_sector(self._rnfl_widget, i, self._rnfl_widget.sector_label(i),
                          self._rnfl)

    def _on_macula_sector_clicked(self, i: int):
        self._edit_sector(self._macula_widget, i, self._macula_widget.sector_label(i),
                          self._macula)

    def _edit_sector(self, widget: SectorWheel, sector_idx: int,
                     display_label: str, source: SectorData | None):
        if self._dataset is None:
            return
        # Belt and braces, as in the save path: a read-only session does not
        # let the figure emit, and the value it would change is in the dataset
        # that gets written to disk.
        if not self._editable or not editing_enabled():
            log.warning("Sector edit refused: this session is read-only")
            return
        current = widget.value(sector_idx)
        current_str = f"{current:.2f}" if isinstance(current, float) else (str(current) if current is not None else "")

        new_str, ok = QInputDialog.getText(
            self, f"Edit {display_label}",
            f"{display_label}  (µm):", text=current_str,
        )
        if not ok:
            return
        new_str = new_str.strip()
        if not new_str:
            return
        if is_na(new_str):
            new_val = NA_VALUE
        else:
            # As in the tag editor: a decimal comma is accepted as a typo for
            # the point, and only a finite number is a thickness.
            try:
                new_val = parse_sector_value(new_str)
            except ValueError:
                new_val = None
            if new_val is None or not math.isfinite(new_val):
                QMessageBox.warning(self, "Invalid Value", "Please enter a number or n/a.")
                return

        # Write back to the DICOM JSON tag FIRST; the figure is repainted only
        # once the dataset actually holds the new value, so display and data
        # cannot diverge.
        if source is None or sector_idx >= len(source.json_keys):
            QMessageBox.warning(
                self, "Not Editable",
                "This wheel is not backed by an editable tag, so the value "
                "cannot be changed.",
            )
            return
        try:
            json_elem = self._dataset[SECTOR_SEQUENCE].value[source.item_index][SECTOR_PAYLOAD]
            raw = json_elem.value
            before = copy.deepcopy(raw)
            # Preserve the element's original payload type: (3F93,1023) is UN in
            # real Topcon files, whose value must stay bytes or save_as raises.
            was_bytes = isinstance(raw, (bytes, bytearray))
            data = decode_payload(raw)
            key = source.json_keys[sector_idx]
            data[key] = stored_sector_value(new_val, data.get(key))
            json_elem.value = encode_payload(data, as_bytes=was_bytes)
        except Exception as e:
            log.error("Sector write-back to (3F93,1023) failed: %s: %s",
                      type(e).__name__, e)
            QMessageBox.warning(self, "Save Failed", f"Could not update DICOM tag:\n{e}")
            return

        new_values = widget.values()
        new_values[sector_idx] = new_val
        widget.set_values(new_values)
        self.last_edit = (before, display_label, current, new_val)
        self.data_modified.emit(json_elem)
