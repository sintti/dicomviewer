"""The window presets' dialogs (D4, SRS-077): naming a new one, and the
table of the user's own in Settings › Viewing.

Neither writes the settings: each says what was chosen, and the window keeps
it. Built-in presets are not in the table, so cannot be changed; a checkbox
hides them.
"""

from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout,
)

from dicomviewer.core.window_presets import (
    ALL_MODALITIES, BUILT_IN, NAME_LIMIT, USER, WindowPreset, number,
)

#: What the table's Modality column says for a preset of every modality.
ALL_TEXT = "All"
NAME, MODALITY_COLUMN, CENTRE, WIDTH = range(4)


class SavePresetDialog(QDialog):
    """Asks for a new preset's name, and whether it is for this modality or
    for all."""

    def __init__(self, readout: str, modality: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Save Window Preset")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Keep the window on screen as a preset:\n{readout}"))
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(NAME_LIMIT)
        self.name_edit.setPlaceholderText("Name")
        self.name_edit.setAccessibleName("Preset name")
        layout.addWidget(self.name_edit)
        self.this_modality = QRadioButton(
            f"This modality ({modality})" if modality else "This modality")
        self.all_modalities = QRadioButton("All modalities")
        group = QButtonGroup(self)
        group.addButton(self.this_modality)
        group.addButton(self.all_modalities)
        # A file with no modality can only give a preset for all.
        self.this_modality.setEnabled(bool(modality))
        (self.this_modality if modality else self.all_modalities).setChecked(True)
        layout.addWidget(self.this_modality)
        layout.addWidget(self.all_modalities)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.name_edit.textChanged.connect(self._enable_save)
        self._enable_save()

    def _enable_save(self):
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(
            bool(self.name_edit.text().strip()))

    def answer(self) -> tuple[str, bool]:
        """The name, and whether the preset is for this modality only."""
        return self.name_edit.text().strip(), self.this_modality.isChecked()


class WindowPresetsDialog(QDialog):
    """The user's presets as a table to add to, remove from, edit and
    reorder; and whether the built-in CT group is offered."""

    def __init__(self, presets, built_in: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Window Presets")
        self.resize(560, 380)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Your presets, offered for images of their modality, or of all. "
            "Drag a row to reorder; double-click a cell to change it."))
        self.table = QTreeWidget()
        self.table.setColumnCount(4)
        self.table.setHeaderLabels(["Name", "Modality", "Centre", "Width"])
        self.table.setRootIsDecorated(False)
        self.table.setAccessibleName("Your window presets")
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.setColumnWidth(NAME, 220)
        layout.addWidget(self.table, stretch=1)
        for preset in presets:
            self._add_row(preset)

        row = QHBoxLayout()
        self.add_button = QPushButton("Add")
        self.add_button.clicked.connect(self.add_preset)
        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(self.remove_selected)
        self.up_button = QPushButton("Move Up")
        self.up_button.clicked.connect(lambda: self.move_selected(-1))
        self.down_button = QPushButton("Move Down")
        self.down_button.clicked.connect(lambda: self.move_selected(1))
        for button in (self.add_button, self.remove_button, self.up_button, self.down_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)

        names = ", ".join(name for name, _wc, _ww in BUILT_IN["CT"])
        self.built_in = QCheckBox(f"Show built-in CT presets ({names})")
        self.built_in.setChecked(built_in)
        layout.addWidget(self.built_in)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_row(self, preset: WindowPreset) -> QTreeWidgetItem:
        item = QTreeWidgetItem([preset.name, preset.modality or ALL_TEXT,
                                number(preset.wc), number(preset.ww)])
        # Moved by dragging, never dropped into another row.
        item.setFlags((item.flags() | Qt.ItemFlag.ItemIsEditable
                       | Qt.ItemFlag.ItemIsDragEnabled) & ~Qt.ItemFlag.ItemIsDropEnabled)
        self.table.addTopLevelItem(item)
        return item

    def add_preset(self):
        """A new row, its name ready to type."""
        item = self._add_row(WindowPreset("New preset", 40, 400, USER, ALL_MODALITIES))
        self.table.setCurrentItem(item)
        self.table.editItem(item, NAME)

    def remove_selected(self):
        item = self.table.currentItem()
        if item is not None:
            self.table.takeTopLevelItem(self.table.indexOfTopLevelItem(item))

    def move_selected(self, step: int):
        item = self.table.currentItem()
        if item is None:
            return
        index = self.table.indexOfTopLevelItem(item)
        target = index + step
        if 0 <= target < self.table.topLevelItemCount():
            self.table.takeTopLevelItem(index)
            self.table.insertTopLevelItem(target, item)
            self.table.setCurrentItem(item)

    def presets(self) -> list[WindowPreset]:
        """The table's presets, in its order; raises ValueError, naming the
        row, for one that is not a preset."""
        presets, seen = [], set()
        for row in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(row)
            name = item.text(NAME).strip()[:NAME_LIMIT]
            modality = item.text(MODALITY_COLUMN).strip().upper()
            modality = ALL_MODALITIES if modality in ("", ALL_TEXT.upper()) else modality
            try:
                wc, ww = float(item.text(CENTRE)), float(item.text(WIDTH))
                if not (math.isfinite(wc) and math.isfinite(ww)):
                    raise ValueError
            except ValueError:
                raise ValueError(f"Row {row + 1}: the centre and width must be numbers.") from None
            if not name:
                raise ValueError(f"Row {row + 1}: give the preset a name.")
            if ww < 1:
                raise ValueError(f"Row {row + 1}: the width must be 1 or more.")
            if (name, modality) in seen:
                raise ValueError(f"Row {row + 1}: “{name}” is there twice for the same modality.")
            seen.add((name, modality))
            presets.append(WindowPreset(name, wc, ww, USER, modality))
        return presets

    def _accept_if_valid(self):
        try:
            self.presets()
        except ValueError as e:
            self.error.setText(str(e))
            return
        self.accept()
