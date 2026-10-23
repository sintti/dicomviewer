"""The DICOM tag tree widget.

Drawn as the design's tags panel (redesign step 7): the elements are listed
under group headings (Patient, Study, Series, ...), and each element row shows
its name and ``(gggg,eeee)`` number above its value, the value cut short with
the whole of it on hover. The four columns are still the rows' data, which the
filter, the editor and the tests read; only the first is drawn.
"""

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate, QToolTip, QTreeWidget,
    QTreeWidgetItem, QTreeWidgetItemIterator,
)

from dicomviewer.core.private_dict import creator_of, private_entry
from dicomviewer.core.search import search_text
from dicomviewer.core.tag_groups import GROUPS, group_of
from dicomviewer.core.values import BINARY_VRS, format_value, tag_str
from dicomviewer.diagnostics import get_logger
from dicomviewer.platform import monospace_font
from dicomviewer.core.validate import ERROR
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import plain_tooltip

log = get_logger(__name__)

#: Per-row search text the four columns do not show: the untruncated value, and
#: a text reading of binary content. Stored already lower-cased, because the
#: filter re-walks the whole tree on every keystroke and the only thing this is
#: ever used for is a case-insensitive match.
SEARCH_ROLE = Qt.ItemDataRole.UserRole + 1
#: Everything a row can match, lower-cased once when the row is built or
#: edited: its four columns and its search text. The filter then makes one
#: substring test per row instead of reading and lower-casing four columns on
#: every pass, which on a 13,000-row tree was most of each keystroke.
ROW_TEXT_ROLE = Qt.ItemDataRole.UserRole + 2
#: Set on a group's header row (Patient, Study, ...): the row is a heading, not
#: an element, and matches no filter of its own (redesign step 7).
GROUP_ROLE = Qt.ItemDataRole.UserRole + 3
#: Set on an element row the SRS-046 rules found fault with: the worse
#: severity of its findings, and their rules and messages for the tooltip (D1).
FINDING_ROLE = Qt.ItemDataRole.UserRole + 4
FINDING_TIP_ROLE = Qt.ItemDataRole.UserRole + 5
#: Set on an element row whose value differs from the saved file (D7).
EDITED_ROLE = Qt.ItemDataRole.UserRole + 6
#: What an edited row says after its name, and its dot's size.
EDITED_TEXT = " · edited"
EDITED_DOT = 6


#: Row heights: an element's two lines (``ui-small`` over ``tag-value``, 6px
#: padding and a 1px rule), a group heading, and a one-line row such as
#: ``Item 0`` or the placeholder.
ELEMENT_ROW_HEIGHT = 46
GROUP_ROW_HEIGHT = 26
LINE_ROW_HEIGHT = 24
#: ``space-md``: the rows' side padding.
ROW_PADDING = 12


def _px_font(base: QFont, pixels: int, weight=QFont.Weight.Normal) -> QFont:
    font = QFont(base)
    font.setPixelSize(pixels)
    font.setWeight(weight)
    return font


class TagRowDelegate(QStyledItemDelegate):
    """Draws a row of the tag tree the way the design's tags panel does."""

    def __init__(self, parent=None):
        super().__init__(parent)
        ui = QFont()
        mono = monospace_font(12)
        self.name_font = _px_font(ui, 12)
        self.number_font = _px_font(mono, 11)
        self.value_font = _px_font(mono, 12)
        self.group_font = _px_font(ui, 11, QFont.Weight.DemiBold)
        self.group_font.setCapitalization(QFont.Capitalization.AllUppercase)
        self.group_font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 106)
        #: Finding marks by (icon, colour), drawn once each.
        self._marks: dict = {}

    def _mark(self, name: str, ink: str):
        key = (name, ink)
        if key not in self._marks:
            self._marks[key] = icon(name, ink, 14)
        return self._marks[key]

    def sizeHint(self, option, index) -> QSize:
        item_kind = _kind(index)
        height = {"element": ELEMENT_ROW_HEIGHT, "group": GROUP_ROW_HEIGHT}.get(
            item_kind, LINE_ROW_HEIGHT)
        return QSize(option.rect.width(), height)

    def paint(self, p, option, index):
        color = themes.color
        kind = _kind(index)
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        p.save()
        if kind != "group":
            if selected:
                p.fillRect(rect, color("selection"))
            elif hovered:
                p.fillRect(rect, color("hover"))
        # On a hover or selected row muted grey is too faint (the design's rule).
        muted = color("fg-strong") if (selected or hovered) else color("fg-muted")
        text = rect.adjusted(ROW_PADDING if kind == "group" else 4, 0, -ROW_PADDING, 0)

        if kind == "group":
            p.setFont(self.group_font)
            p.setPen(color("fg-muted"))
            # The rows it shows: all of them, or those a filter leaves.
            item = self.parent().itemFromIndex(index)
            count = str(sum(not item.child(i).isHidden()
                            for i in range(item.childCount())))
            p.drawText(text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       count)
            p.drawText(text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       index.data())
        elif kind == "element":
            element = index.data(Qt.ItemDataRole.UserRole)
            name = getattr(element, "name", "") or index.siblingAtColumn(2).data()
            # The VR beside the number: an editor needs to know what it may type.
            vr = index.siblingAtColumn(1).data() or ""
            number = f"{vr}  {index.data()}" if vr else index.data()
            value = index.siblingAtColumn(3).data() or ""
            top = QRect(text.left(), rect.top() + 6, text.width(), 17)
            bottom = QRect(text.left(), top.bottom() + 1, text.width(), 16)

            p.setFont(self.number_font)
            number_width = QFontMetrics(self.number_font).horizontalAdvance(number)
            p.setPen(muted)
            p.drawText(top, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       number)
            p.setFont(self.name_font)
            name_rect = top.adjusted(0, 0, -(number_width + 8), 0)
            severity = index.siblingAtColumn(0).data(FINDING_ROLE)
            if severity:
                # Before the name: the row keeps its colours (D1).
                mark = "error" if severity == ERROR else "alert"
                token = "error-fg" if severity == ERROR else "warning-fg"
                self._mark(mark, themes.active_theme()[token]).paint(
                    p, QRect(name_rect.left(), name_rect.top() + 1, 14, 14))
                name_rect.setLeft(name_rect.left() + 18)
            if index.siblingAtColumn(0).data(EDITED_ROLE):
                # A dot before the name and "· edited" after it (D7).
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color("modified-fg"))
                centre = name_rect.center().y()
                p.drawEllipse(name_rect.left() + 1, centre - EDITED_DOT // 2,
                              EDITED_DOT, EDITED_DOT)
                name_rect.setLeft(name_rect.left() + EDITED_DOT + 6)
                metrics = QFontMetrics(self.name_font)
                suffix = metrics.horizontalAdvance(EDITED_TEXT)
                shown = metrics.elidedText(name, Qt.TextElideMode.ElideRight,
                                           max(name_rect.width() - suffix, 0))
                p.setPen(color("fg-strong") if (selected or hovered) else color("fg"))
                p.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           shown)
                p.setPen(muted)
                after = name_rect.adjusted(metrics.horizontalAdvance(shown), 0, 0, 0)
                p.drawText(after, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           EDITED_TEXT)
            else:
                p.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           QFontMetrics(self.name_font).elidedText(
                               name, Qt.TextElideMode.ElideRight, name_rect.width()))

            brush = index.siblingAtColumn(3).data(Qt.ItemDataRole.ForegroundRole)
            p.setPen(brush.color() if brush is not None else color("fg-strong"))
            p.setFont(self.value_font)
            p.drawText(bottom, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       QFontMetrics(self.value_font).elidedText(
                           value, Qt.TextElideMode.ElideRight, bottom.width()))
        else:
            brush = index.data(Qt.ItemDataRole.ForegroundRole)
            p.setPen(brush.color() if brush is not None else color("fg"))
            p.setFont(self.name_font)
            p.drawText(text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       QFontMetrics(self.name_font).elidedText(
                           index.data() or "", Qt.TextElideMode.ElideRight, text.width()))

        p.setPen(QPen(color("border"), 1))
        p.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())
        p.restore()

    def helpEvent(self, event, view, option, index):
        """The whole value on hover, shown as written; over a private
        element's name, where the name came from."""
        if event.type() == QEvent.Type.ToolTip and _kind(index) == "element":
            about = index.siblingAtColumn(2).data(Qt.ItemDataRole.ToolTipRole)
            if index.column() == 2 and about:
                QToolTip.showText(event.globalPos(), about, view)
                return True
            value = index.siblingAtColumn(3).data() or ""
            findings = index.siblingAtColumn(0).data(FINDING_TIP_ROLE)
            if findings:
                value = f"{findings}\n\n{value}" if value else findings
            QToolTip.showText(event.globalPos(), plain_tooltip(value), view)
            return True
        return super().helpEvent(event, view, option, index)


def _private_tooltip(entry, creator, vr) -> str:
    """Where a private element's name came from, and what VR it says."""
    lines = [entry.name, f"Private Creator: {creator}", f"From {entry.source}"]
    if entry.vr and entry.vr != vr:
        lines.append(f"The dictionary gives VR {entry.vr}; the file has {vr}.")
    return "\n".join(lines)


def _kind(index) -> str:
    """``group``, ``element`` or ``line`` (Item N, placeholder, error notes)."""
    if index.data(GROUP_ROLE):
        return "group"
    if index.data(Qt.ItemDataRole.UserRole) is not None:
        return "element"
    if index.siblingAtColumn(1).data():          # an unreadable element: has a VR
        return "element"
    return "line"


def _row_text(item: QTreeWidgetItem) -> str:
    columns = "\0".join(item.text(col) for col in range(item.columnCount()))
    # The name the panel shows ("Patient's Name") is matched too, not only the
    # keyword in the Description column (redesign step 9).
    element = item.data(0, Qt.ItemDataRole.UserRole)
    name = getattr(element, "name", "") if element is not None else ""
    if name and name != item.text(2):
        columns += "\0" + name
    searchable = item.data(0, SEARCH_ROLE)
    return (columns.lower() + "\0" + searchable) if searchable else columns.lower()


def _store_row_text(item: QTreeWidgetItem) -> None:
    item.setData(0, ROW_TEXT_ROLE, _row_text(item))


def _descendant_count(item: QTreeWidgetItem) -> int:
    return sum(1 + _descendant_count(item.child(i)) for i in range(item.childCount()))


def is_group(item: QTreeWidgetItem) -> bool:
    """Whether *item* is a group's header row rather than an element's."""
    return bool(item.data(0, GROUP_ROLE))


def element_rows(tree: QTreeWidget) -> list[QTreeWidgetItem]:
    """The top-level element rows, group by group, in the order shown.

    The rows that sat at the top of the tree before it was grouped; a
    placeholder or error row, which has no group, is one of them.
    """
    rows = []
    root = tree.invisibleRootItem()
    for i in range(root.childCount()):
        item = root.child(i)
        if is_group(item):
            rows.extend(item.child(j) for j in range(item.childCount()))
        else:
            rows.append(item)
    return rows


def _tag_of(item: QTreeWidgetItem) -> int | None:
    """The tag of an element row; an unreadable one's, from its number."""
    element = item.data(0, Qt.ItemDataRole.UserRole)
    if element is not None:
        return int(element.tag)
    text = item.text(0)
    if is_group(item) or len(text) != 11 or text[0] != "(":
        return None
    try:
        return int(text[1:5] + text[6:10], 16)
    except ValueError:
        return None


class DicomTagTree(QTreeWidget):
    COLUMNS = ["Tag", "VR", "Description", "Value"]

    # Emitted when the user double-clicks an editable element row.
    # Payload: (pydicom DataElement, QTreeWidgetItem)
    edit_requested = Signal(object, object)

    # Emitted whenever the match set or the position within it changes.
    # Payload: (1-based position, total matches); position is 0 when no match
    # is current, which is the state a fresh filter leaves behind.
    matches_changed = Signal(int, int)

    def __init__(self, parent=None, editable: bool = True):
        super().__init__(parent)
        # Whether a double-click is an edit gesture at all. Passed in, and
        # changed through set_editable, rather than read from the mode here:
        # the window switches the mode and everything built from it together,
        # and a widget that asked for itself could disagree with the menus.
        self._editable = editable
        #: Rows in the tree, sequence item nodes included; set by populate().
        self.row_count = 0
        #: The rows the last set_findings() marked, by validation path.
        self.finding_rows: dict = {}
        self.edited_rows: dict = {}
        self.setColumnCount(len(self.COLUMNS))
        self.setHeaderLabels(self.COLUMNS)
        self.setObjectName(themes.TAG_TREE)
        self.setRootIsDecorated(True)
        # Element rows are two lines and headings one, so heights vary.
        self.setUniformRowHeights(False)
        self.setIndentation(12)
        self.setMouseTracking(True)         # for the hover wash
        self.setHeaderHidden(True)
        self.setItemDelegate(TagRowDelegate(self))
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self._filter_text = ""      # the filter currently applied to the rows
        # Rows matching the filter in their own right, in document order, and
        # the position within them that next/previous steps through. Ancestors
        # kept visible for context are not matches and are not stepped onto.
        self._matches: list[QTreeWidgetItem] = []
        self._match_index = -1
        # The dimmed colour rows were last drawn in, so that a theme switch
        # can find them: a row's brush is fixed when the row is made.
        self._dimmed = self.palette().mid().color()

        # One drawn column, as wide as the panel; the rest are data.
        header = self.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, len(self.COLUMNS)):
            self.setColumnHidden(column, True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.itemDoubleClicked.connect(self._on_double_click)

    def drawRow(self, painter, option, index):
        # A group heading's band runs the whole width, under its fold arrow too.
        if index.data(GROUP_ROLE):
            painter.fillRect(option.rect, themes.color("editor-bg"))
        super().drawRow(painter, option, index)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            self._recolour_dimmed_rows()
        super().changeEvent(event)

    def _recolour_dimmed_rows(self):
        """Bring the dimmed rows (``Item i``, placeholders) to the new palette."""
        dimmed = self.palette().mid().color()
        if dimmed == self._dimmed:
            return
        iterator = QTreeWidgetItemIterator(self)
        while iterator.value():
            item = iterator.value()
            if item.foreground(0).color() == self._dimmed:
                item.setForeground(0, dimmed)
            iterator += 1
        self._dimmed = dimmed

    def populate(self, dataset, parent_item=None):
        if parent_item is None:
            self.clear()
            self._filter_text = ""      # fresh tree: no filter is applied to it
            # clear() deletes the rows the match list points at, so it has to go
            # with them rather than be left holding freed items.
            self._reset_matches()
            self.row_count = 0
            self.finding_rows = {}
            self.edited_rows = {}
            # Top-level elements are listed under their group's heading, made
            # as the first element of each group turns up.
            groups: dict[str, QTreeWidgetItem] = {}

            def root_for(tag) -> QTreeWidgetItem:
                name = group_of(tag)
                if name not in groups:
                    groups[name] = self._group_item(name)
                return groups[name]
        else:
            def root_for(_tag) -> QTreeWidgetItem:
                return parent_item

        # Iterate via raw tag keys so a single malformed element (e.g. a DS
        # value containing ',' instead of '.') doesn't abort the whole tree.
        for tag_key in list(dataset.keys()):
            try:
                element = dataset[tag_key]
            except Exception as e:
                tag_text = f"({tag_key.group:04X},{tag_key.element:04X})" if hasattr(tag_key, "group") else str(tag_key)
                log.warning("Element %s could not be read: %s: %s",
                            tag_text, type(e).__name__, e)
                item = QTreeWidgetItem([tag_text, "??", "<decode error>", f"<unreadable: {e}>"])
                item.setForeground(3, QColor("red"))
                _store_row_text(item)
                root_for(tag_key).addChild(item)
                self.row_count += 1
                continue

            try:
                tag = tag_str(element.tag)
                vr = element.VR
                private = None if element.keyword else private_entry(dataset, element.tag)
                desc = element.keyword or (private.name if private else element.name)
                value = format_value(element)
            except Exception as e:
                private = None
                tag = tag_str(element.tag) if hasattr(element, "tag") else "(????,????)"
                vr = getattr(element, "VR", "??")
                log.warning("Element %s (VR %s) could not be decoded: %s: %s",
                            tag, vr, type(e).__name__, e)
                desc = "<decode error>"
                value = f"<unreadable: {e}>"

            item = QTreeWidgetItem([tag, vr, desc, value])
            item.setTextAlignment(0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            if private is not None:
                item.setToolTip(2, plain_tooltip(_private_tooltip(
                    private, creator_of(dataset, element.tag), vr)))
            # Store the DataElement reference so we can edit it later
            item.setData(0, Qt.ItemDataRole.UserRole, element)
            # ...and the text the Value column does not show.
            self._store_search_text(item, element, value)
            _store_row_text(item)
            root_for(element.tag).addChild(item)
            self.row_count += 1

            self._add_sequence_items(item, element)

        if parent_item is None:
            # Filled before they are added, so the view lays out each group once.
            self.addTopLevelItems([groups[name] for name in GROUPS if name in groups])
            # The groups and their elements open, sequences showing their items.
            self.expandToDepth(1)
            # A fresh tree carries no filter, so it has no matches. Said out
            # loud, because the filter field is cleared with its signals
            # blocked on load and would otherwise leave a stale count behind.
            self._emit_matches()

    @staticmethod
    def _group_item(name: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([name, "", "", ""])
        item.setData(0, GROUP_ROLE, True)
        # A heading matches nothing itself; it shows while one of its rows does.
        item.setData(0, ROW_TEXT_ROLE, "")
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        return item

    def _add_sequence_items(self, item: QTreeWidgetItem, element):
        """Add an "Item N" node, and its elements, for each item of an SQ."""
        try:
            is_sq_with_items = element.VR == "SQ" and element.value
        except Exception:
            is_sq_with_items = False
        if not is_sq_with_items:
            return
        try:
            for i, seq_item in enumerate(element.value):
                seq_node = QTreeWidgetItem([f"Item {i}", "", "", ""])
                seq_node.setForeground(0, self.palette().mid())
                _store_row_text(seq_node)
                item.addChild(seq_node)
                self.row_count += 1
                self.populate(seq_item, seq_node)
        except Exception as e:
            # The sequence cannot be inspected. Drop whatever was built from it
            # and leave the element as a single leaf row, so the rest of the
            # dataset still renders.
            log.warning("Sequence %s could not be expanded: %s: %s",
                        tag_str(element.tag), type(e).__name__, e)
            self.row_count -= _descendant_count(item)
            item.takeChildren()

    def rebuild_sequence(self, item: QTreeWidgetItem, element):
        """Rebuild the rows under an SQ element's row after it was edited."""
        self.row_count -= _descendant_count(item)
        item.takeChildren()
        self._add_sequence_items(item, element)
        item.setExpanded(True)

    def _store_search_text(self, item: QTreeWidgetItem, element, displayed: str):
        """Attach the searchable text of *element* to *item*.

        Stored only when it says something the four columns do not: for an
        ordinary short value the Value column already carries it, and keeping a
        second copy would roughly double the tree's share of a large dataset
        for no gain. Stored lower-cased, because the filter re-walks every row
        on every keystroke and this is only ever used for a case-insensitive
        match.

        Always written, never only added to: a row whose value has been edited
        down to something short must lose the text it carried before, or the
        filter would go on matching a value that is no longer there.
        """
        try:
            searchable = search_text(element)
        except Exception:
            searchable = ""
        useful = searchable and searchable != displayed
        item.setData(0, SEARCH_ROLE, searchable.lower() if useful else None)

    def refresh_row(self, item: QTreeWidgetItem, element):
        """Re-render one row's value after its element has been edited."""
        displayed = format_value(element)
        item.setText(3, displayed)
        self._store_search_text(item, element, displayed)
        _store_row_text(item)

    def refresh_element(self, element):
        """Refresh the row showing *element*, after another view changed it."""
        stack = [self.invisibleRootItem()]
        while stack:
            item = stack.pop()
            for i in range(item.childCount()):
                child = item.child(i)
                if child.data(0, Qt.ItemDataRole.UserRole) is element:
                    self.refresh_row(child, element)
                    self.reapply_filter()
                    return
                stack.append(child)

    # ── Findings (SRS-046, D1) ───────────────────────────────────────────────

    def rows_for_paths(self, paths) -> dict:
        """The row of each validation path in *paths* the tree shows.

        A path is ``((sequence tag, item index), ..., tag)``: the element's
        row is found under its sequence's ``Item N`` nodes. A path the tree
        has no row for (the File Meta Information, which it does not list)
        is left out.
        """
        top: dict[int, QTreeWidgetItem] = {}
        for row in element_rows(self):
            tag = _tag_of(row)
            if tag is not None:
                top.setdefault(tag, row)
        found = {}
        for path in paths:
            row = self._row_for_path(path, top)
            if row is not None:
                found[path] = row
        return found

    def item_for_path(self, path) -> QTreeWidgetItem | None:
        return self.rows_for_paths([path]).get(path)

    @staticmethod
    def _row_for_path(path, top) -> QTreeWidgetItem | None:
        rows = top
        row = None
        for step in path:
            tag, index = step if isinstance(step, tuple) else (step, None)
            row = rows.get(tag)
            if row is None:
                return None
            if index is not None:
                if index >= row.childCount():
                    return None
                node = row.child(index)
                rows = {}
                for i in range(node.childCount()):
                    child = node.child(i)
                    child_tag = _tag_of(child)
                    if child_tag is not None:
                        rows.setdefault(child_tag, child)
        return row

    def set_findings(self, findings) -> dict:
        """Mark each row a finding is about; return the rows, by path.

        A row with several findings shows the worse severity and lists
        them all in its tooltip. Marks from before are cleared.
        """
        iterator = QTreeWidgetItemIterator(self)
        while iterator.value():
            item = iterator.value()
            if item.data(0, FINDING_ROLE):
                item.setData(0, FINDING_ROLE, None)
                item.setData(0, FINDING_TIP_ROLE, None)
            iterator += 1
        findings = [f for f in findings or () if f.path is not None]
        rows = self.rows_for_paths({f.path for f in findings})
        for finding in findings:
            item = rows.get(finding.path)
            if item is None:
                continue
            if item.data(0, FINDING_ROLE) != ERROR:
                item.setData(0, FINDING_ROLE, finding.severity)
            line = f"{finding.severity} {finding.rule}: {finding.message}"
            tip = item.data(0, FINDING_TIP_ROLE)
            item.setData(0, FINDING_TIP_ROLE, f"{tip}\n{line}" if tip else line)
        self.viewport().update()
        self.finding_rows = rows
        return rows

    def set_edited(self, paths) -> dict:
        """Mark the rows of *paths*, whose values differ from the saved file
        (D7); marks from before are cleared. Return the rows, by path."""
        iterator = QTreeWidgetItemIterator(self)
        while iterator.value():
            item = iterator.value()
            if item.data(0, EDITED_ROLE):
                item.setData(0, EDITED_ROLE, None)
                item.setData(2, Qt.ItemDataRole.AccessibleTextRole, None)
            iterator += 1
        rows = self.rows_for_paths(set(paths))
        for item in rows.values():
            item.setData(0, EDITED_ROLE, True)
            item.setData(2, Qt.ItemDataRole.AccessibleTextRole, f"{item.text(2)}, edited")
        self.viewport().update()
        self.edited_rows = rows
        return rows

    def show_row(self, item: QTreeWidgetItem):
        """Make *item* current and scroll to it, its ancestors expanded."""
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self.setCurrentItem(item)
        self.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)

    def set_editable(self, editable: bool):
        """Whether a double-click on an element row asks to edit it."""
        self._editable = editable

    def _on_double_click(self, item: QTreeWidgetItem, _column: int):
        if not self._editable:
            return  # a read-only session: double-click is not an edit gesture
        element = item.data(0, Qt.ItemDataRole.UserRole)
        if element is None:
            return  # sequence "Item N" nodes have no element
        is_pixel_data = element.tag == (0x7FE0, 0x0010)
        if is_pixel_data or element.VR in BINARY_VRS:
            return  # binary data is not editable
        self.edit_requested.emit(element, item)

    def filter(self, text: str):
        text = text.strip().lower()
        self._filter_text = text
        matches: list[QTreeWidgetItem] = []

        def match_item(item: QTreeWidgetItem) -> bool:
            # The four columns and the text they do not show (an untruncated
            # value, or what a binary block reads as), lower-cased when the row
            # was built. A row added without it, e.g. a sequence rebuilt after
            # an edit, is read the slow way.
            row_text = item.data(0, ROW_TEXT_ROLE)
            return text in (row_text if row_text is not None else _row_text(item))

        def set_visible(item: QTreeWidgetItem, parent_match: bool) -> bool:
            self_match = match_item(item) if text else True
            # Collected on the way down, so the list comes out in document
            # order and next/previous step the way the eye reads the tree.
            if text and self_match:
                matches.append(item)
            child_match = False
            for i in range(item.childCount()):
                if set_visible(item.child(i), self_match or parent_match):
                    child_match = True
            visible = not text or self_match or child_match or parent_match
            item.setHidden(not visible)
            # Expand on a descendant match too, so every ancestor of a match is
            # opened and the match is actually reachable.
            if text and (self_match or child_match):
                item.setExpanded(True)
            return visible

        root = self.invisibleRootItem()
        for i in range(root.childCount()):
            set_visible(root.child(i), False)

        self._matches = matches
        # No match is current until the user steps onto one: typing should
        # narrow the tree, not yank the selection around under the typing.
        self._match_index = -1
        self._emit_matches()

    @property
    def filter_text(self) -> str:
        """The filter applied to the rows, lower-cased; empty when none is."""
        return self._filter_text

    def shown_elements(self) -> set[int] | None:
        """``id()`` of each element whose row the filter leaves showing, or
        None when no filter is applied and every row shows.

        For an export of what the reader is looking at: a row counts as
        showing when neither it nor any row above it is hidden.
        """
        if not self._filter_text:
            return None
        shown: set[int] = set()

        def visit(item):
            if item.isHidden():
                return
            element = item.data(0, Qt.ItemDataRole.UserRole)
            if element is not None:
                shown.add(id(element))
            for i in range(item.childCount()):
                visit(item.child(i))

        root = self.invisibleRootItem()
        for i in range(root.childCount()):
            visit(root.child(i))
        return shown

    def reapply_filter(self):
        """Re-run the active filter, e.g. after a row's value changed.

        The current match stays current if it still matches, so stepping on
        after an edit continues from the row that was edited instead of
        starting again from the top.
        """
        if not self._filter_text:
            return
        current = (self._matches[self._match_index]
                   if 0 <= self._match_index < len(self._matches) else None)
        self.filter(self._filter_text)
        if current is not None:
            for index, match in enumerate(self._matches):
                if match is current:
                    self._match_index = index
                    self._emit_matches()
                    break

    # ── Match navigation ─────────────────────────────────────────────────────

    @property
    def match_count(self) -> int:
        """How many rows match the active filter in their own right."""
        return len(self._matches)

    @property
    def match_position(self) -> int:
        """1-based position of the current match, or 0 when none is current."""
        if 0 <= self._match_index < len(self._matches):
            return self._match_index + 1
        return 0

    def next_match(self) -> bool:
        """Select the next match, wrapping at the end. False when none exist."""
        return self._step_match(1)

    def previous_match(self) -> bool:
        """Select the previous match, wrapping at the start."""
        return self._step_match(-1)

    def _step_match(self, step: int) -> bool:
        if not self._matches:
            return False

        if self._match_index < 0:
            # The first step lands on the first match going forward and on the
            # last going back, so stepping backwards from a fresh filter
            # reaches the end of the file rather than repeating the start.
            index = 0 if step > 0 else len(self._matches) - 1
        else:
            index = (self._match_index + step) % len(self._matches)

        item = self._matches[index]
        try:
            self.setCurrentItem(item)
            self.scrollToItem(item)
        except RuntimeError:
            # The row was deleted underneath the list by something that did not
            # go through populate(). Drop the stale set rather than raise.
            self._reset_matches()
            self._emit_matches()
            return False

        self._match_index = index
        self._emit_matches()
        return True

    def _reset_matches(self):
        self._matches = []
        self._match_index = -1

    def _emit_matches(self):
        self.matches_changed.emit(self.match_position, self.match_count)
