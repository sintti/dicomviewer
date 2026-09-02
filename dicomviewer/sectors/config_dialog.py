"""The dialog that binds a sector wheel to a private-tag sequence item."""

import json

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from dicomviewer.core.values import (
    NA_VALUE, NUMERIC_VRS, _parse_sector_value, tag_str,
)
from dicomviewer.platform import _monospace_font


class SectorConfigDialog(QDialog):
    """Pick a DICOM tag (or type values) to populate a sector widget."""

    def __init__(self, dataset, n_sectors: int, widget_title: str, parent=None):
        super().__init__(parent)
        self._dataset = dataset
        self._n = n_sectors
        self._result_values = None
        self._result_desc = ""
        self.setWindowTitle(f"Configure {widget_title}")
        self.setMinimumWidth(580)
        self._setup_ui()
        self._populate_tags()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            "Select a numeric DICOM tag to use as sector values:"
        ))
        self._tag_list = QTreeWidget()
        self._tag_list.setHeaderLabels(["Tag", "Name", "Count", "Values"])
        self._tag_list.setAlternatingRowColors(True)
        self._tag_list.setRootIsDecorated(False)
        self._tag_list.setMinimumHeight(200)
        hdr = self._tag_list.header()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self._tag_list.setColumnWidth(1, 200)
        self._tag_list.currentItemChanged.connect(self._on_tag_selected)
        layout.addWidget(self._tag_list)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(sep)

        layout.addWidget(QLabel(
            f"Values ({self._n} numbers, comma-separated — edit freely):"
        ))
        self._val_edit = QLineEdit()
        self._val_edit.setPlaceholderText(
            ", ".join(["100"] * self._n)
        )
        self._val_edit.setFont(_monospace_font(11))
        layout.addWidget(self._val_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _populate_tags(self):
        for elem in self._dataset:
            if elem.VR not in NUMERIC_VRS:
                continue
            try:
                raw = elem.value
                if isinstance(raw, (int, float)):
                    vals = [float(raw)]
                elif hasattr(raw, "__iter__"):
                    vals = [float(v) for v in raw]
                else:
                    continue
                preview = ", ".join(
                    f"{v:.1f}" for v in vals[:12]
                )
                if len(vals) > 12:
                    preview += "…"
                item = QTreeWidgetItem([
                    tag_str(elem.tag),
                    elem.keyword or elem.name,
                    str(len(vals)),
                    preview,
                ])
                item.setData(0, Qt.ItemDataRole.UserRole, (elem, vals))
                self._tag_list.addTopLevelItem(item)
            except Exception:
                continue

    def _on_tag_selected(self, current, _prev):
        if current is None:
            return
        data = current.data(0, Qt.ItemDataRole.UserRole)
        if data:
            _, vals = data
            self._val_edit.setText(
                ", ".join(f"{v:.2f}" for v in vals)
            )
            self._result_desc = f"{current.text(0)} {current.text(1)}"

    def _on_accept(self):
        text = self._val_edit.text().strip()
        if not text:
            self.reject()
            return
        try:
            parts = [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]
            vals = [float(p) for p in parts]
        except ValueError as e:
            QMessageBox.warning(self, "Invalid Values", str(e))
            return
        if len(vals) < self._n:
            QMessageBox.warning(
                self, "Too Few Values",
                f"Need at least {self._n} values, got {len(vals)}.",
            )
            return
        self._result_values = vals[: self._n]
        if not self._result_desc:
            self._result_desc = "Manual entry"
        self.accept()

    def get_result(self):
        return self._result_values, self._result_desc
