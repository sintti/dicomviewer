"""The Bytes tab, and the tags panel's row menu that opens it (D3, SRS-076).

The tab shows the element current in the active slot's tags panel, as bytes,
and follows that panel while it is the panel's current tab. It is opened on
an element by the row menu's Inspect bytes, Ctrl+I, or a double-click on a
binary, UN, Pixel Data or undecodable element, in either session mode.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu

from dicomviewer.app import settings_store
from dicomviewer.core.raw_bytes import (
    dataset_at, element_at, element_bytes, is_sequence, opens_bytes,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.ui.bytes_view import NO_SELECTION, SEQUENCE, BytesPage
from dicomviewer.ui.tag_tree import is_group

log = get_logger(__name__)

BYTES = settings_store.BYTES_TAB


class BytesMixin:
    """Builds the Bytes tab and the row menu, and keeps the tab on the element."""

    def _setup_bytes_tab(self):
        self.bytes_page = BytesPage()
        self.bottom_panel.add_tab(BYTES, "Bytes", self.bytes_page)
        self.bottom_panel.tab_changed.connect(
            lambda key: key == BYTES and self._describe_bytes())
        self.inspect_action = QAction("&Inspect Bytes", self)
        self.inspect_action.setShortcut("Ctrl+I")
        self.inspect_action.setToolTip("Show the selected element's bytes in the panel")
        self.inspect_action.triggered.connect(lambda: self.inspect_bytes())

    def _wire_bytes(self, slot):
        """A slot's tags panel opens the tab, offers the row menu, and is
        followed while the tab is current."""
        tree = slot.tag_tree
        tree.currentItemChanged.connect(
            lambda _new, _old: slot is self.active_slot and self._describe_bytes())
        tree.inspect_requested.connect(lambda item: self._inspect_in(slot, item))
        tree.customContextMenuRequested.connect(lambda pos: self._row_menu(slot, pos))

    # ── Opening ───────────────────────────────────────────────────────────────

    def inspect_bytes(self, item=None):
        """Open the Bytes tab on *item* (the active tags panel's current row
        by default), and put focus in the bytes."""
        tree = self.tag_tree
        if item is not None and tree.currentItem() is not item:
            tree.setCurrentItem(item)
        self.bottom_panel.set_current(BYTES)
        self.set_bottom_panel_shown(True, focus=False)
        self._describe_bytes()
        self.bytes_page.focus_view()

    def _inspect_in(self, slot, item):
        self.activate_slot(slot)
        self.inspect_bytes(item)

    # ── What the tab shows ────────────────────────────────────────────────────

    def _describe_bytes(self):
        """Show the active slot's current element, while the tab is current."""
        if not hasattr(self, "bytes_page") or self.bottom_panel.current != BYTES:
            return
        page = self.bytes_page
        slot = self.active_slot
        dataset = slot.document.dataset
        item = slot.tag_tree.currentItem()
        path = slot.tag_tree.path_of(item) if dataset is not None else None
        if path is None:
            item_node = item is not None and not is_group(item) and item.childCount() > 0
            page.show_message(SEQUENCE if item_node else NO_SELECTION)
            return
        holder = dataset_at(dataset, path)
        element = element_at(holder, path[-1]) if holder is not None else None
        if element is None:
            page.show_message(NO_SELECTION)
            return
        if is_sequence(element):
            page.show_message(SEQUENCE)
            return
        try:
            found = element_bytes(holder, element, slot.document.stored, top=dataset)
        except Exception as e:          # noqa: BLE001 - the tab says so, the rest goes on
            log.warning("Bytes of %s could not be read: %s", path[-1], type(e).__name__)
            page.show_message(f"The bytes of this element could not be read: {e}")
            return
        page.show_element(found)

    # ── The row menu ──────────────────────────────────────────────────────────

    def _row_menu(self, slot, pos):
        """The tags panel row's menu: Inspect bytes, Copy tag, Copy value,
        and Edit value… in an editing session."""
        self.activate_slot(slot)
        tree = slot.tag_tree
        item = tree.itemAt(pos) or tree.currentItem()
        if item is None or tree.path_of(item) is None:
            return
        tree.setCurrentItem(item)
        self._exec_menu(self._build_row_menu(slot, item), tree.viewport().mapToGlobal(pos))

    def _exec_menu(self, menu: QMenu, where):
        menu.exec(where)

    def _build_row_menu(self, slot, item) -> QMenu:
        menu = QMenu(slot.tag_tree)
        inspect = menu.addAction("Inspect Bytes")
        inspect.setShortcut(self.inspect_action.shortcut())
        inspect.triggered.connect(lambda: self.inspect_bytes(item))
        menu.addAction("Copy Tag").triggered.connect(
            lambda: QGuiApplication.clipboard().setText(item.text(0)))
        menu.addAction("Copy Value").triggered.connect(
            lambda: QGuiApplication.clipboard().setText(item.text(3)))
        if self.editing_enabled:
            menu.addSeparator()
            edit = menu.addAction("Edit Value…")
            element = item.data(0, Qt.ItemDataRole.UserRole)
            # Where SRS-018 refuses an edit, the item says so by being disabled.
            edit.setEnabled(element is not None and not opens_bytes(element))
            edit.triggered.connect(lambda: self._on_edit_requested(element, item))
        return menu
