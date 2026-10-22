"""The single-tag edit dialog."""

import json

import pydicom

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QVBoxLayout,
)

from dicomviewer.core.values import (
    BINARY_VRS, NUMERIC_VRS, parse_edit_str, tag_str, value_to_edit_str,
)
from dicomviewer.platform import monospace_font
from dicomviewer.ui.plain_text import plain_label
from dicomviewer.ui.theme import MUTED_TEXT


class TagEditDialog(QDialog):
    """Dialog for editing a single DICOM tag value."""

    def __init__(self, element, parent=None):
        super().__init__(parent)
        self._element = element
        self._result_value = None
        self._edit_widget = None
        self._setup_ui()

    def _setup_ui(self):
        vr = self._element.VR
        desc = self._element.keyword if self._element.keyword else self._element.name
        self.setWindowTitle(f"Edit {tag_str(self._element.tag)} — {desc}")
        self.setMinimumWidth(640)

        layout = QVBoxLayout(self)

        # Info header
        form = QFormLayout()
        form.addRow("Tag:", QLabel(tag_str(self._element.tag)))
        form.addRow("VR:", QLabel(vr))
        form.addRow("Description:", plain_label(desc))
        layout.addLayout(form)

        is_pixel_data = self._element.tag == (0x7FE0, 0x0010)

        if is_pixel_data or vr in BINARY_VRS:
            try:
                size = len(self._element.value) if self._element.value else 0
            except Exception:
                size = 0
            lbl = QLabel(f"Binary data ({size:,} bytes) — not editable")
            lbl.setObjectName(MUTED_TEXT)
            layout.addWidget(lbl)

        elif vr == "SQ":
            layout.addWidget(QLabel("Sequence items as DICOM JSON (array of objects, one per item):"))
            self._edit_widget = QPlainTextEdit()
            self._edit_widget.setFont(monospace_font(11))
            self._edit_widget.setMinimumHeight(320)
            try:
                seq_list = [json.loads(item.to_json()) for item in (self._element.value or [])]
                json_str = json.dumps(seq_list, indent=2)
            except Exception as e:
                json_str = f"// Error serializing sequence: {e}"
            self._edit_widget.setPlainText(json_str)
            layout.addWidget(self._edit_widget)

        else:
            hint = "Multiple values are backslash-separated, e.g.  1.5\\2.0" if vr in NUMERIC_VRS else ""
            if hint:
                layout.addWidget(QLabel(hint))
            layout.addWidget(QLabel("Value:"))
            self._edit_widget = QLineEdit()
            self._edit_widget.setFont(monospace_font(12))
            self._edit_widget.setText(value_to_edit_str(self._element.value))
            layout.addWidget(self._edit_widget)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        if self._edit_widget is None:
            buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        layout.addWidget(buttons)

    def _on_accept(self):
        if self._edit_widget is None:
            self.reject()
            return

        vr = self._element.VR

        if vr == "SQ":
            try:
                seq_list = json.loads(self._edit_widget.toPlainText())
                if not isinstance(seq_list, list):
                    raise ValueError("Top-level value must be a JSON array")
                new_seq = pydicom.Sequence([
                    pydicom.Dataset.from_json(item) for item in seq_list
                ])
                self._result_value = new_seq
            except Exception as e:
                QMessageBox.warning(self, "Invalid JSON", f"Could not parse sequence:\n{e}")
                return
        else:
            # Unstripped: leading spaces are part of an LT, ST or UT value, and
            # parse_edit_str strips wherever the VR does not keep them.
            text = self._edit_widget.text()
            try:
                self._result_value = parse_edit_str(text, vr)
            except Exception as e:
                QMessageBox.warning(self, "Invalid Value", f"Could not parse value for VR {vr}:\n{e}")
                return

        self.accept()

    def get_result_value(self):
        return self._result_value
