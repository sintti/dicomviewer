"""The DICOM tag tree widget."""

from pydicom.sequence import Sequence

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QHeaderView, QTreeWidget, QTreeWidgetItem,
)

from dicomviewer.core.values import BINARY_VRS, format_value, tag_str
from dicomviewer.platform import _monospace_font


class DicomTagTree(QTreeWidget):
    COLUMNS = ["Tag", "VR", "Description", "Value"]

    # Emitted when the user double-clicks an editable element row.
    # Payload: (pydicom DataElement, QTreeWidgetItem)
    edit_requested = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(len(self.COLUMNS))
        self.setHeaderLabels(self.COLUMNS)
        self.setAlternatingRowColors(True)
        self.setRootIsDecorated(True)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self._filter_text = ""      # the filter currently applied to the rows

        header = self.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.setColumnWidth(2, 240)

        self.setFont(_monospace_font(12))
        self.itemDoubleClicked.connect(self._on_double_click)

    def populate(self, dataset, parent_item=None):
        if parent_item is None:
            self.clear()
            self._filter_text = ""      # fresh tree: no filter is applied to it
            root = self.invisibleRootItem()
        else:
            root = parent_item

        # Iterate via raw tag keys so a single malformed element (e.g. a DS
        # value containing ',' instead of '.') doesn't abort the whole tree.
        for tag_key in list(dataset.keys()):
            try:
                element = dataset[tag_key]
            except Exception as e:
                tag_text = f"({tag_key.group:04X},{tag_key.element:04X})" if hasattr(tag_key, "group") else str(tag_key)
                item = QTreeWidgetItem([tag_text, "??", "<decode error>", f"<unreadable: {e}>"])
                item.setForeground(3, QColor("red"))
                root.addChild(item)
                continue

            try:
                tag = tag_str(element.tag)
                vr = element.VR
                desc = element.keyword if element.keyword else element.name
                value = format_value(element)
            except Exception as e:
                tag = tag_str(element.tag) if hasattr(element, "tag") else "(????,????)"
                vr = getattr(element, "VR", "??")
                desc = "<decode error>"
                value = f"<unreadable: {e}>"

            item = QTreeWidgetItem([tag, vr, desc, value])
            item.setTextAlignment(0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            # Store the DataElement reference so we can edit it later
            item.setData(0, Qt.ItemDataRole.UserRole, element)
            root.addChild(item)

            try:
                is_sq_with_items = element.VR == "SQ" and element.value
            except Exception:
                is_sq_with_items = False
            if is_sq_with_items:
                try:
                    for i, seq_item in enumerate(element.value):
                        seq_node = QTreeWidgetItem([f"Item {i}", "", "", ""])
                        seq_node.setForeground(0, self.palette().mid())
                        item.addChild(seq_node)
                        self.populate(seq_item, seq_node)
                except Exception:
                    # The sequence cannot be inspected. Drop whatever was built
                    # from it and leave the element as a single leaf row, so the
                    # rest of the dataset still renders.
                    item.takeChildren()

        if parent_item is None:
            self.expandToDepth(0)

    def _on_double_click(self, item: QTreeWidgetItem, _column: int):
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

        def match_item(item: QTreeWidgetItem) -> bool:
            for col in range(item.columnCount()):
                if text in item.text(col).lower():
                    return True
            return False

        def set_visible(item: QTreeWidgetItem, parent_match: bool) -> bool:
            self_match = match_item(item) if text else True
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

    def reapply_filter(self):
        """Re-run the active filter, e.g. after a row's value changed."""
        if self._filter_text:
            self.filter(self._filter_text)
