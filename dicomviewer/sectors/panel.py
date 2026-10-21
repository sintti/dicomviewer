"""The sector panel: shows the wheels for a dataset and writes edits back."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QInputDialog, QMessageBox, QVBoxLayout,
    QWidget,
)

from dicomviewer.core.values import (
    NA_VALUE, _is_na, _lenient_float, _set_element_value,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.editing import editing_enabled
from dicomviewer.sectors.config_dialog import SectorConfigDialog
from dicomviewer.sectors.detection import _try_auto_macula, _try_auto_rnfl
from dicomviewer.sectors.payload import (
    decode_payload, encode_payload, stored_sector_value,
)
from dicomviewer.sectors.widgets import (
    Macula6Widget, RNFL12Widget, _SectorBase,
)
from dicomviewer.ui.plain_text import plain_label

log = get_logger(__name__)


class SectorPanel(QWidget):
    """Panel with RNFL-12 and Macula-6 sector wheels + in-place sector editing."""

    data_modified = pyqtSignal()   # emitted whenever a sector value is saved

    def __init__(self, parent=None, editable: bool = True):
        super().__init__(parent)
        self._dataset = None
        # Whether a sector click offers to change the value behind it. The
        # wheels themselves stay readable either way -- this panel's first job
        # is showing the numbers, and only its second is correcting them.
        self._editable = editable
        # Stored so click handlers know where to write back
        self._macula_item_idx: int | None = None
        self._macula_json_keys: list[str] = []
        self._rnfl_item_idx: int | None = None
        self._rnfl_json_keys: list[str] = []
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        for attr, cls in [("_rnfl", RNFL12Widget), ("_macula", Macula6Widget)]:
            widget = cls()
            widget.set_editable(self._editable)
            setattr(self, attr + "_widget", widget)
            root.addWidget(widget, stretch=1)

            info = plain_label()
            info.setStyleSheet("color: #888; font-size: 10px;")
            info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            info.setWordWrap(True)
            setattr(self, attr + "_info", info)
            root.addWidget(info)

        # Connected in either mode: a wheel that is not editable does not emit,
        # and _edit_sector refuses for itself, so the mode can be switched
        # without rewiring.
        self._rnfl_widget.sector_clicked.connect(self._on_rnfl_sector_clicked)
        self._macula_widget.sector_clicked.connect(self._on_macula_sector_clicked)

    def set_editable(self, editable: bool):
        """Whether clicking a sector offers to change the value behind it."""
        self._editable = editable
        self._rnfl_widget.set_editable(editable)
        self._macula_widget.set_editable(editable)

    def clear(self):
        """Empty both wheels and forget the dataset."""
        self._dataset = None
        self._rnfl_widget.clear()
        self._macula_widget.clear()
        self._rnfl_info.setText("")
        self._macula_info.setText("")
        self._macula_item_idx = None
        self._macula_json_keys = []
        self._rnfl_item_idx = None
        self._rnfl_json_keys = []

    def load_dataset(self, ds) -> bool:
        """Populate both wheels from ds.  Returns True if any data was found."""
        self.clear()
        self._dataset = ds
        found = False

        vals, total, desc, midx, mkeys = self._try_auto_macula(ds)
        if vals:
            self._macula_widget.set_values(vals)
            self._macula_widget.set_total(total)
            self._macula_info.setText(desc)
            self._macula_item_idx = midx
            self._macula_json_keys = mkeys
            found = True

        rvals, rtotal, rlabels, rdesc, ridx, rkeys = self._try_auto_rnfl(ds)
        if rvals:
            self._rnfl_widget.set_values(rvals)
            self._rnfl_widget.set_total(rtotal)
            self._rnfl_widget.set_sector_labels(rlabels)
            self._rnfl_info.setText(rdesc)
            self._rnfl_item_idx = ridx
            self._rnfl_json_keys = rkeys
            found = True

        return found

    # ── Sector click → edit → save ────────────────────────────────────────────

    def _on_rnfl_sector_clicked(self, i: int):
        self._edit_sector(
            self._rnfl_widget, i,
            self._rnfl_widget._sector_labels[i] if i < len(self._rnfl_widget._sector_labels) else str(i),
            self._rnfl_item_idx, self._rnfl_json_keys,
        )

    def _on_macula_sector_clicked(self, i: int):
        self._edit_sector(
            self._macula_widget, i,
            Macula6Widget.LABELS[i] if i < len(Macula6Widget.LABELS) else str(i),
            self._macula_item_idx, self._macula_json_keys,
        )

    def _edit_sector(self, widget: _SectorBase, sector_idx: int,
                     display_label: str, item_idx: int | None,
                     json_keys: list[str]):
        if self._dataset is None:
            return
        # Belt and braces, as in the save path: a read-only session does not
        # let the wheel emit, and the value it would change is in the dataset
        # that gets written to disk.
        if not self._editable or not editing_enabled():
            log.warning("Sector edit refused: this session is read-only")
            return
        current = widget._values[sector_idx]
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
        if _is_na(new_str):
            new_val = NA_VALUE
        else:
            try:
                new_val = float(new_str)
            except ValueError:
                QMessageBox.warning(self, "Invalid Value", "Please enter a number or n/a.")
                return

        # Write back to the DICOM JSON tag FIRST; the wheel is repainted only once
        # the dataset actually holds the new value, so display and data cannot diverge.
        if item_idx is None or not json_keys or sector_idx >= len(json_keys):
            QMessageBox.warning(
                self, "Not Editable",
                "This wheel is not backed by an editable tag, so the value "
                "cannot be changed.",
            )
            return
        try:
            json_elem = self._dataset[0x3F93, 0x101F].value[item_idx][0x3F93, 0x1023]
            raw = json_elem.value
            # Preserve the element's original payload type: (3F93,1023) is UN in
            # real Topcon files, whose value must stay bytes or save_as raises.
            was_bytes = isinstance(raw, (bytes, bytearray))
            data = decode_payload(raw)
            key = json_keys[sector_idx]
            data[key] = stored_sector_value(new_val, data.get(key))
            json_elem.value = encode_payload(data, as_bytes=was_bytes)
        except Exception as e:
            log.error("Sector write-back to (3F93,1023) failed: %s: %s",
                      type(e).__name__, e)
            QMessageBox.warning(self, "Save Failed", f"Could not update DICOM tag:\n{e}")
            return

        new_values = list(widget._values)
        new_values[sector_idx] = new_val
        widget.set_values(new_values)
        self.data_modified.emit()

    # The detection heuristics live in dicomviewer.sectors.detection; they are
    # re-bound here because they are part of this panel's own contract.
    _try_auto_macula = staticmethod(_try_auto_macula)
    _try_auto_rnfl = staticmethod(_try_auto_rnfl)

