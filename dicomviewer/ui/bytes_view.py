"""The Bytes tab: one element's value as bytes (D3, SRS-076).

A facts row (the element, its VR as stored, the declared and present lengths,
where it starts in the file), a toolbar (Hex, Text or Numbers, and what each
reads with; Go to offset; the selection, Copy and Save bytes…), and the byte
view under them.

The byte view draws only the rows on screen, so a value of several megabytes
opens at once. It never changes the value it shows.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QAbstractScrollArea, QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QToolButton,
    QVBoxLayout, QWidget,
)

from dicomviewer.core import raw_bytes as rb
from dicomviewer.platform import monospace_font
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon

HEX, TEXT, NUMBERS = "hex", "text", "numbers"
MODE_NAMES = {HEX: "Hex", TEXT: "Text", NUMBERS: "Numbers"}
#: The design's byte view: 12px mono, 20px rows, sixteen bytes a row.
ROW_HEIGHT = 20
BYTES_PER_ROW = 16
NUMBERS_PER_ROW = 4
PADDING = 12
#: Columns of a Hex row, in characters: the offset, then each byte, then the
#: text column.
HEX_START = 10
TEXT_START = HEX_START + BYTES_PER_ROW * 3 + 2

NO_SELECTION = "Select an element in the tags panel, or choose Inspect bytes from its menu."
SEQUENCE = "A sequence has no bytes of its own. Choose an element inside it."
END = "End of the bytes present."


def _mono() -> QFont:
    font = monospace_font(12)
    font.setPixelSize(12)
    return font


def _hex_column(index: int) -> int:
    """The character column byte *index* of a row starts at."""
    return HEX_START + index * 3 + (1 if index >= BYTES_PER_ROW // 2 else 0)


class ByteView(QAbstractScrollArea):
    """The bytes, read three ways, drawn a screenful at a time."""

    #: The selection changed: (first byte, byte after the last), or (-1, -1).
    selection_changed = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.BYTE_VIEW)
        self.setAccessibleName("Bytes")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        self.font_ = _mono()
        self.setFont(self.font_)
        self._data = b""
        self._mode = HEX
        self._codecs = ["ascii"]
        self._number_vr = "US"
        self._little = True
        self._end_note = ""
        #: The selection as anchor and cursor, byte indices; None for none.
        self._anchor: int | None = None
        self._cursor: int | None = None
        self._text = ""
        self._numbers: list = []
        self._dragging = False

    # ── What is shown ─────────────────────────────────────────────────────────

    def set_bytes(self, data: bytes, little: bool = True, codecs=("ascii",),
                  end_note: str = ""):
        self._data = bytes(data)
        self._little = little
        self._codecs = list(codecs) or ["ascii"]
        self._end_note = end_note
        self._anchor = self._cursor = None
        self._read()
        self.verticalScrollBar().setValue(0)
        self._emit_selection()

    @property
    def data(self) -> bytes:
        return self._data

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str):
        """Hex, Text or Numbers; the selection is kept."""
        self._mode = mode
        self._read()

    def set_codecs(self, codecs):
        self._codecs = list(codecs) or ["ascii"]
        self._read()

    def set_number_vr(self, vr: str):
        self._number_vr = vr
        self._read()

    @property
    def number_vr(self) -> str:
        return self._number_vr

    def _read(self):
        """Read the bytes the way the mode says, and lay the rows out again."""
        self._text = rb.decoded_text(self._data, self._codecs) if self._mode == TEXT else ""
        self._numbers = (rb.numbers(self._data, self._number_vr, self._little)
                         if self._mode == NUMBERS else [])
        self._layout_rows()

    def text_lines(self) -> int:
        return max(1, (self.viewport().width() - 2 * PADDING) // self._char_width())

    def data_rows(self) -> int:
        if self._mode == HEX:
            return math.ceil(len(self._data) / BYTES_PER_ROW)
        if self._mode == TEXT:
            return math.ceil(len(self._text) / self.text_lines())
        return math.ceil(len(self._numbers) / NUMBERS_PER_ROW)

    def end_lines(self) -> list[str]:
        """The end marker: where the bytes end, and what is missing."""
        lines = [END + (f" {self._end_note}" if self._end_note else "")]
        if self._mode == NUMBERS:
            left = rb.leftover(self._data, self._number_vr)
            if left:
                lines.append(f"{left} byte{'' if left == 1 else 's'} left over, too few "
                             f"for one {self._number_vr}.")
        return lines

    def _char_width(self) -> int:
        return max(1, QFontMetrics(self.font_).horizontalAdvance("0"))

    def _layout_rows(self):
        rows = self.data_rows() + len(self.end_lines()) + 1
        page = max(1, self.viewport().height() // ROW_HEIGHT)
        bar = self.verticalScrollBar()
        bar.setRange(0, max(0, rows - page))
        bar.setPageStep(page)
        bar.setSingleStep(1)
        width = (TEXT_START + BYTES_PER_ROW) * self._char_width() + 2 * PADDING
        if self._mode != HEX:
            width = 0
        horizontal = self.horizontalScrollBar()
        horizontal.setRange(0, max(0, width - self.viewport().width()))
        horizontal.setPageStep(self.viewport().width())
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_rows()

    # ── Selection ─────────────────────────────────────────────────────────────

    def selection(self) -> tuple[int, int] | None:
        """(first byte, byte after the last), or None."""
        if self._anchor is None or self._cursor is None or not self._data:
            return None
        return min(self._anchor, self._cursor), max(self._anchor, self._cursor) + 1

    def select(self, start: int, end: int):
        """Select bytes *start* up to but not including *end*."""
        if not self._data:
            return
        start = max(0, min(start, len(self._data) - 1))
        end = max(start + 1, min(end, len(self._data)))
        self._anchor, self._cursor = start, end - 1
        self._show_byte(self._cursor)
        self._emit_selection()

    def clear_selection(self):
        self._anchor = self._cursor = None
        self._emit_selection()

    def go_to(self, offset: int) -> bool:
        """Put the cursor on byte *offset*, and show it; False if there is none."""
        if not 0 <= offset < len(self._data):
            return False
        self.select(offset, offset + 1)
        return True

    def selected_bytes(self) -> bytes:
        span = self.selection()
        return self._data[span[0]:span[1]] if span else self._data

    def copy_text(self) -> str:
        """What Copy gives: the selection, or all, read the way it is shown."""
        data = self.selected_bytes()
        if self._mode == HEX:
            return rb.hex_text(data)
        if self._mode == TEXT:
            return rb.decoded_text(data, self._codecs)
        span = self.selection()
        size = rb.NUMBER_VRS[self._number_vr][1]
        first = 0 if span is None else math.ceil(span[0] / size)
        last = len(self._numbers) if span is None else span[1] // size
        return "\n".join(rb.number_text(v) for v in self._numbers[first:last])

    def _emit_selection(self):
        span = self.selection()
        self.selection_changed.emit(*(span or (-1, -1)))
        self.viewport().update()

    def _row_of(self, index: int) -> int:
        if self._mode == HEX:
            return index // BYTES_PER_ROW
        if self._mode == TEXT:
            return index // self.text_lines()
        return index // rb.NUMBER_VRS[self._number_vr][1] // NUMBERS_PER_ROW

    def _show_byte(self, index: int):
        row = self._row_of(index)
        bar = self.verticalScrollBar()
        if row < bar.value():
            bar.setValue(row)
        elif row >= bar.value() + bar.pageStep():
            bar.setValue(row - bar.pageStep() + 1)

    def _byte_at(self, point: QPoint) -> int | None:
        """The byte under *point* in Hex (either column), or None."""
        if not self._data:
            return None
        row = self.verticalScrollBar().value() + point.y() // ROW_HEIGHT
        x = point.x() + self.horizontalScrollBar().value() - PADDING
        column = x // self._char_width()
        if self._mode == HEX:
            if TEXT_START <= column < TEXT_START + BYTES_PER_ROW:
                within = column - TEXT_START
            elif HEX_START <= column < TEXT_START - 1:
                within = min(range(BYTES_PER_ROW), key=lambda i: abs(_hex_column(i) + 0.5 - column))
            else:
                return None
            index = row * BYTES_PER_ROW + within
        elif self._mode == TEXT and rb.single_byte(self._codecs):
            index = row * self.text_lines() + max(0, column)
        elif self._mode == NUMBERS:
            size = rb.NUMBER_VRS[self._number_vr][1]
            cell = max(0, x) // (self.viewport().width() // NUMBERS_PER_ROW or 1)
            index = (row * NUMBERS_PER_ROW + min(cell, NUMBERS_PER_ROW - 1)) * size
        else:
            return None
        return index if 0 <= index < len(self._data) else None

    def mousePressEvent(self, event):
        index = self._byte_at(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and index is not None:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier and self._anchor is not None:
                self._cursor = index
            else:
                self._anchor = self._cursor = index
            self._dragging = True
            self._emit_selection()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            index = self._byte_at(event.position().toPoint())
            if index is not None and index != self._cursor:
                self._cursor = index
                self._show_byte(index)
                self._emit_selection()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            event.ignore()                  # the panel's: back to the slot
            return
        step = {HEX: BYTES_PER_ROW, TEXT: self.text_lines()}.get(
            self._mode, rb.NUMBER_VRS[self._number_vr][1] * NUMBERS_PER_ROW)
        unit = rb.NUMBER_VRS[self._number_vr][1] if self._mode == NUMBERS else 1
        page = step * max(1, self.verticalScrollBar().pageStep() - 1)
        moves = {
            Qt.Key.Key_Left: -unit, Qt.Key.Key_Right: unit,
            Qt.Key.Key_Up: -step, Qt.Key.Key_Down: step,
            Qt.Key.Key_PageUp: -page, Qt.Key.Key_PageDown: page,
        }
        if not self._data or key not in moves and key not in (Qt.Key.Key_Home, Qt.Key.Key_End):
            super().keyPressEvent(event)
            return
        cursor = self._cursor if self._cursor is not None else 0
        control = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if key == Qt.Key.Key_Home:
            cursor = 0 if control else cursor - cursor % step
        elif key == Qt.Key.Key_End:
            cursor = len(self._data) - 1 if control else min(cursor - cursor % step + step - 1,
                                                             len(self._data) - 1)
        else:
            cursor = max(0, min(cursor + moves[key], len(self._data) - 1))
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier and self._anchor is not None:
            self._cursor = cursor
        else:
            self._anchor = self._cursor = cursor
        self._show_byte(cursor)
        self._emit_selection()

    # ── Drawing ───────────────────────────────────────────────────────────────

    def paintEvent(self, _event):
        p = QPainter(self.viewport())
        color = themes.color
        p.fillRect(self.viewport().rect(), color("editor-bg"))
        p.setFont(self.font_)
        cw = self._char_width()
        first = self.verticalScrollBar().value()
        visible = self.viewport().height() // ROW_HEIGHT + 2
        rows = self.data_rows()
        span = self.selection()
        left = PADDING - self.horizontalScrollBar().value()
        for screen_row in range(visible):
            row = first + screen_row
            y = screen_row * ROW_HEIGHT
            if row < rows:
                if self._mode == HEX:
                    self._paint_hex_row(p, row, y, left, cw, span)
                elif self._mode == TEXT:
                    self._paint_text_row(p, row, y, left, cw, span)
                else:
                    self._paint_numbers_row(p, row, y, left, span)
            else:
                end = self.end_lines()
                index = row - rows - 1          # a blank row before the marker
                if 0 <= index < len(end):
                    p.setFont(QApplication.font())
                    p.setPen(color("fg-muted"))
                    p.drawText(QRect(PADDING, y, self.viewport().width() - PADDING, ROW_HEIGHT),
                               Qt.AlignmentFlag.AlignVCenter, end[index])
                    p.setFont(self.font_)
        p.end()

    def _cell(self, p, x, y, w, text, pen, selected):
        if selected:
            p.fillRect(QRect(x, y + 1, w, ROW_HEIGHT - 2), themes.color("selection"))
            pen = themes.color("fg-strong")
        p.setPen(pen)
        p.drawText(QRect(x, y, w, ROW_HEIGHT), Qt.AlignmentFlag.AlignVCenter, text)

    def _paint_hex_row(self, p, row, y, left, cw, span):
        color = themes.color
        start = row * BYTES_PER_ROW
        chunk = self._data[start:start + BYTES_PER_ROW]
        p.setPen(color("fg-muted"))
        p.drawText(QRect(left, y, 9 * cw, ROW_HEIGHT), Qt.AlignmentFlag.AlignVCenter,
                   f"{start:08X}")
        for i, byte in enumerate(chunk):
            selected = span is not None and span[0] <= start + i < span[1]
            self._cell(p, left + _hex_column(i) * cw, y, 2 * cw, f"{byte:02X}",
                       color("fg"), selected)
            char = rb.printable(byte)
            self._cell(p, left + (TEXT_START + i) * cw, y, cw, char,
                       color("fg-muted") if char == rb.DOT else color("fg"), selected)

    def _paint_text_row(self, p, row, y, left, cw, span):
        color = themes.color
        per_row = self.text_lines()
        start = row * per_row
        line = self._text[start:start + per_row]
        mark = span if rb.single_byte(self._codecs) else None
        for i, char in enumerate(line):
            selected = mark is not None and mark[0] <= start + i < mark[1]
            self._cell(p, left + i * cw, y, cw, char,
                       color("fg-muted") if char == rb.DOT else color("fg"), selected)

    def _paint_numbers_row(self, p, row, y, left, span):
        color = themes.color
        size = rb.NUMBER_VRS[self._number_vr][1]
        width = max(1, (self.viewport().width() - 2 * PADDING) // NUMBERS_PER_ROW)
        metrics = QFontMetrics(self.font_)
        for i in range(NUMBERS_PER_ROW):
            index = row * NUMBERS_PER_ROW + i
            if index >= len(self._numbers):
                break
            x = left + i * width
            selected = span is not None and index * size < span[1] and (index + 1) * size > span[0]
            label = f"[{index}]"
            label_width = metrics.horizontalAdvance(label + " ")
            p.setPen(color("fg-muted"))
            p.drawText(QRect(x, y, label_width, ROW_HEIGHT), Qt.AlignmentFlag.AlignVCenter, label)
            self._cell(p, x + label_width, y, width - label_width - 8,
                       rb.number_text(self._numbers[index]), color("fg"), selected)


class Fact(QWidget):
    """A fact of the facts row: a small label over its value."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(1)
        self.label = QLabel(label)
        self.label.setObjectName(themes.BYTES_FACT_LABEL)
        self.value = QLabel()
        self.value.setTextFormat(Qt.TextFormat.PlainText)
        self.value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.icon = QLabel()
        self.icon.setFixedSize(14, 14)
        self.icon.hide()
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        line.addWidget(self.icon)
        line.addWidget(self.value)
        column.addWidget(self.label)
        column.addLayout(line)
        self.setAccessibleName(label)

    def set(self, text: str, warning: bool = False):
        self.value.setText(text)
        self.value.setAccessibleName(f"{self.label.text()}: {text}")
        self.icon.setVisible(warning)
        if warning:
            self.icon.setPixmap(icon("alert", themes.active_theme()["warning-fg"]).pixmap(14, 14))


class BytesPage(QWidget):
    """The Bytes tab's page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.found: rb.ElementBytes | None = None
        self._fragment = -1                 # -1: the whole value

        self.message = QLabel(NO_SELECTION)
        self.message.setObjectName(themes.MUTED_TEXT)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.message.setContentsMargins(12, 10, 12, 10)

        # The facts row.
        self.element_fact = Fact("Element")
        self.vr_fact = Fact("Stored VR")
        self.declared_fact = Fact("Declared length")
        self.present_fact = Fact("Present")
        self.offset_fact = Fact("File offset")
        self.source_fact = Fact("Read from")
        facts = QFrame()
        facts.setObjectName(themes.BYTES_FACTS)
        facts_row = QHBoxLayout(facts)
        facts_row.setContentsMargins(12, 6, 12, 6)
        facts_row.setSpacing(24)
        for fact in (self.element_fact, self.vr_fact, self.declared_fact,
                     self.present_fact, self.offset_fact, self.source_fact):
            facts_row.addWidget(fact)
        facts_row.addStretch(1)

        # The toolbar.
        self.fragment_combo = QComboBox()
        self.fragment_combo.setAccessibleName("Fragment")
        self.fragment_combo.activated.connect(self._on_fragment)
        self.mode_buttons: dict[str, QToolButton] = {}
        self._modes = QButtonGroup(self)
        self._modes.setExclusive(True)
        modes = QWidget()
        modes.setObjectName(themes.SEGMENTED)
        modes_row = QHBoxLayout(modes)
        modes_row.setContentsMargins(0, 0, 0, 0)
        modes_row.setSpacing(0)
        for mode, name in MODE_NAMES.items():
            button = QToolButton()
            button.setText(name)
            button.setCheckable(True)
            button.setAccessibleName(f"Read as {name}")
            button.clicked.connect(lambda _c=False, mode=mode: self.set_mode(mode))
            self._modes.addButton(button)
            self.mode_buttons[mode] = button
            modes_row.addWidget(button)
        self.mode_buttons[HEX].setChecked(True)
        self.charset_combo = QComboBox()
        self.charset_combo.setAccessibleName("Character set")
        self.charset_combo.activated.connect(self._on_charset)
        self.vr_combo = QComboBox()
        self.vr_combo.setAccessibleName("Read numbers as")
        self.vr_combo.activated.connect(self._on_number_vr)
        self.offset_field = QLineEdit()
        self.offset_field.setPlaceholderText("Go to offset")
        self.offset_field.setAccessibleName("Go to offset")
        self.offset_field.setToolTip("An offset in hex (0x40) or decimal (64); Enter goes to it")
        self.offset_field.setFixedWidth(120)
        self.offset_field.returnPressed.connect(self._go_to)
        self.selection_label = QLabel()
        self.selection_label.setObjectName(themes.MUTED_TEXT)
        self.copy_button = QPushButton("Copy")
        self.copy_button.setAutoDefault(False)
        self.copy_button.setToolTip("Copy the selection, or the whole value, as it is shown")
        self.copy_button.clicked.connect(self.copy)
        self.save_button = QPushButton("Save bytes…")
        self.save_button.setAutoDefault(False)
        self.save_button.clicked.connect(self.save)
        toolbar = QFrame()
        toolbar.setObjectName(themes.BYTES_TOOLBAR)
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(12, 4, 12, 4)
        bar.setSpacing(8)
        for widget in (self.fragment_combo, modes, self.charset_combo, self.vr_combo,
                       self.offset_field):
            bar.addWidget(widget)
        bar.addStretch(1)
        for widget in (self.selection_label, self.copy_button, self.save_button):
            bar.addWidget(widget)

        self.view = ByteView()
        self.view.selection_changed.connect(self._on_selection)
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(facts)
        column.addWidget(toolbar)
        column.addWidget(self.view, stretch=1)

        self._stack = QStackedWidget()
        self._stack.addWidget(self.message)
        self._stack.addWidget(content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._stack)
        self.setFocusProxy(self.view)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._fill_vr_combo(True)
        self._show_mode_controls()

    # ── What it shows ─────────────────────────────────────────────────────────

    @property
    def showing_message(self) -> bool:
        return self._stack.currentWidget() is self.message

    def show_message(self, text: str):
        """In place of the bytes: nothing selected, or a sequence."""
        self.found = None
        self.message.setText(text)
        self._stack.setCurrentWidget(self.message)
        self.view.set_bytes(b"")

    def show_element(self, found: rb.ElementBytes):
        """Show *found*; the reading chosen (Hex, Text or Numbers) is kept."""
        same = self.found is not None and self.found.tag == found.tag
        self.found = found
        self._fill_facts()
        self._fill_charsets()
        self._fill_vr_combo(found.little_endian)
        self.fragment_combo.clear()
        self.fragment_combo.setVisible(found.fragments is not None)
        if found.fragments is not None:
            self.fragment_combo.addItem(
                f"All · {rb.count(found.present)} bytes", -1)
            total = len(found.fragments) - 1
            for i, fragment in enumerate(found.fragments):
                words = ("Basic Offset Table" if i == 0 else f"Fragment {i} of {total}")
                self.fragment_combo.addItem(f"{words} · {rb.count(len(fragment))} bytes", i)
        if not same or found.fragments is None:
            self._fragment = -1
        index = self.fragment_combo.findData(self._fragment)
        self.fragment_combo.setCurrentIndex(max(index, 0))
        self._show_bytes()
        self._stack.setCurrentIndex(1)

    def _fill_facts(self):
        found = self.found
        self.element_fact.set(f"{found.number} {found.name}".strip())
        if found.stored_vr:
            vr = found.stored_vr
            if found.dictionary_vr and found.stored_vr not in found.dictionary_vr.split(" or "):
                vr += f" (dictionary: {found.dictionary_vr})"
        else:
            vr = f"Not stored (implicit VR; dictionary: {found.dictionary_vr or 'none'})"
        self.vr_fact.set(vr)
        self.declared_fact.set("Undefined (encapsulated)" if found.declared is None
                               else f"{rb.count(found.declared)} bytes")
        self.present_fact.set(rb.length_words(found), warning=found.difference != 0)
        self.offset_fact.setVisible(found.offset is not None)
        if found.offset is not None:
            self.offset_fact.set(f"0x{found.offset:08X} ({rb.count(found.offset)})")
        self.source_fact.setVisible(found.source == rb.ENCODED)
        self.source_fact.set("The value as it now is: not yet saved")

    def _show_bytes(self):
        found = self.found
        data = found.data if self._fragment < 0 else found.fragments[self._fragment]
        note = ""
        if self._fragment < 0 and found.difference < 0:
            missing = -found.difference
            note = f"{rb.count(missing)} declared byte{'' if missing == 1 else 's'} " \
                   f"{'is' if missing == 1 else 'are'} missing."
        self.view.set_bytes(data, found.little_endian, self._codecs(), note)

    @property
    def shown_bytes(self) -> bytes:
        return self.view.data

    # ── Readings ──────────────────────────────────────────────────────────────

    @property
    def mode(self) -> str:
        return self.view.mode

    def set_mode(self, mode: str):
        self.mode_buttons[mode].setChecked(True)
        self.view.set_mode(mode)
        self._show_mode_controls()

    def _show_mode_controls(self):
        self.charset_combo.setVisible(self.view.mode == TEXT)
        self.vr_combo.setVisible(self.view.mode == NUMBERS)

    def _fill_charsets(self):
        current = self.charset_combo.currentData()
        self.charset_combo.clear()
        declared = (f"{self.found.charset_label} (declared)" if self.found.charset_label
                    else "ISO_IR 6 (the default; none declared)")
        self.charset_combo.addItem(declared, tuple(self.found.codecs))
        for name, codec in rb.TEXT_CHARSETS:
            self.charset_combo.addItem(name, (codec,))
        index = self.charset_combo.findData(current) if current is not None else 0
        # A chosen set is kept from element to element; the declared one
        # follows the element's own.
        self.charset_combo.setCurrentIndex(index if index > 0 else 0)

    def _codecs(self):
        return list(self.charset_combo.currentData() or ("ascii",))

    def _on_charset(self, _index: int):
        self.view.set_codecs(self._codecs())

    def _fill_vr_combo(self, little: bool):
        current = self.view.number_vr
        order = "little endian" if little else "big endian"
        self.vr_combo.clear()
        for vr in rb.NUMBER_VRS:
            self.vr_combo.addItem(f"{vr} · {order}", vr)
        self.vr_combo.setCurrentIndex(max(self.vr_combo.findData(current), 0))

    def _on_number_vr(self, _index: int):
        self.view.set_number_vr(self.vr_combo.currentData())

    def _on_fragment(self, _index: int):
        self._fragment = self.fragment_combo.currentData()
        self._show_bytes()

    def set_fragment(self, index: int):
        """Show fragment *index* (0 is the Basic Offset Table); -1 for all."""
        self.fragment_combo.setCurrentIndex(max(self.fragment_combo.findData(index), 0))
        self._on_fragment(self.fragment_combo.currentIndex())

    # ── Selection, Go to, Copy, Save ──────────────────────────────────────────

    def _on_selection(self, start: int, end: int):
        if start < 0:
            self.selection_label.setText("")
            return
        size = end - start
        self.selection_label.setText(
            f"Selected 0x{start:X}–0x{end - 1:X} · {rb.count(size)} byte{'' if size == 1 else 's'}")

    def _go_to(self):
        offset = rb.parse_offset(self.offset_field.text())
        if offset is not None and self.view.go_to(offset):
            self.offset_field.setToolTip("An offset in hex (0x40) or decimal (64); Enter goes to it")
            self.view.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self.offset_field.selectAll()
            self.offset_field.setToolTip(
                f"There is no byte at {self.offset_field.text().strip() or 'that offset'}: "
                f"the bytes shown run from 0 to {max(len(self.view.data) - 1, 0)}.")

    def copy(self) -> str:
        text = self.view.copy_text()
        QGuiApplication.clipboard().setText(text)
        return text

    def save(self) -> str | None:
        """Write the bytes shown (the value, or the fragment) to a chosen file."""
        if self.found is None:
            return None
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Bytes", self.found.file_name, "Binary Files (*.bin);;All Files (*)")
        if not path:
            return None
        try:
            with open(path, "wb") as handle:
                handle.write(self.view.data)
        except OSError as e:
            QMessageBox.critical(self, "Save Failed", f"Could not save the bytes:\n{e}")
            return None
        return path

    def focus_view(self):
        self.view.setFocus(Qt.FocusReason.OtherFocusReason)
