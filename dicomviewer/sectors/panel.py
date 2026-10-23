"""The sector panel: shows the wheels for a dataset and writes edits back."""

import copy
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QInputDialog, QMessageBox, QVBoxLayout, QWidget

from dicomviewer.core.values import NA_VALUE, is_na, parse_sector_value
from dicomviewer.diagnostics import get_logger
from dicomviewer.editing import editing_enabled
from dicomviewer.sectors.detection import SectorData, detect_macula, detect_rnfl
from dicomviewer.sectors.payload import (
    decode_payload, encode_payload, stored_sector_value,
)
from dicomviewer.sectors.tags import SECTOR_PAYLOAD, SECTOR_SEQUENCE
from dicomviewer.sectors.widgets import (
    Macula6Widget, RNFL12Widget, SectorWheel,
)
from dicomviewer.ui.plain_text import plain_label
from dicomviewer.ui.theme import SECTOR_NOTE, VIEWPORT

log = get_logger(__name__)


class SectorPanel(QWidget):
    """Panel with RNFL-12 and Macula-6 sector wheels + in-place sector editing."""

    # Emitted whenever a sector value is saved, with the payload element it changed.
    data_modified = Signal(object)

    def __init__(self, parent=None, editable: bool = True):
        super().__init__(parent)
        self._dataset = None
        # Whether a sector click offers to change the value behind it. The
        # wheels themselves stay readable either way -- this panel's first job
        # is showing the numbers, and only its second is correcting them.
        self._editable = editable
        #: The last edit, for the history (D7): the payload's value before it,
        #: the sector's name, and the sector's value before and after.
        self.last_edit: tuple | None = None
        # What each wheel shows and where it came from, so a click knows
        # where to write back.
        self._macula: SectorData | None = None
        self._rnfl: SectorData | None = None
        self._setup_ui()

    def _setup_ui(self):
        # The wheels are a figure drawn in light ink, like the image is, so
        # they sit on the same black surface in either theme.
        self.setObjectName(VIEWPORT)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        for attr, cls in [("_rnfl", RNFL12Widget), ("_macula", Macula6Widget)]:
            widget = cls()
            widget.set_editable(self._editable)
            setattr(self, attr + "_widget", widget)
            root.addWidget(widget, stretch=1)

            info = plain_label()
            info.setObjectName(SECTOR_NOTE)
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
        # What each wheel shows and where in the dataset it came from.
        self._macula: SectorData | None = None
        self._rnfl: SectorData | None = None

    def reload(self) -> bool:
        """Detect the wheels again from the dataset, after it was edited elsewhere."""
        if self._dataset is None:
            return False
        return self.load_dataset(self._dataset)

    def load_dataset(self, ds) -> bool:
        """Populate both wheels from ds.  Returns True if any data was found."""
        self.clear()
        self._dataset = ds
        found = False

        macula = detect_macula(ds)
        if macula is not None:
            self._macula_widget.set_values(macula.values)
            self._macula_widget.set_total(macula.total)
            self._macula_info.setText(macula.description)
            self._macula = macula
            found = True

        rnfl = detect_rnfl(ds)
        if rnfl is not None:
            self._rnfl_widget.set_values(rnfl.values)
            self._rnfl_widget.set_total(rnfl.total)
            self._rnfl_widget.set_sector_labels(rnfl.labels)
            self._rnfl_info.setText(rnfl.description)
            self._rnfl = rnfl
            found = True

        return found

    # ── Sector click → edit → save ────────────────────────────────────────────

    def _on_rnfl_sector_clicked(self, i: int):
        self._edit_sector(self._rnfl_widget, i, self._rnfl_widget.sector_label(i),
                          self._rnfl)

    def _on_macula_sector_clicked(self, i: int):
        self._edit_sector(
            self._macula_widget, i,
            Macula6Widget.LABELS[i] if i < len(Macula6Widget.LABELS) else str(i),
            self._macula,
        )

    def _edit_sector(self, widget: SectorWheel, sector_idx: int,
                     display_label: str, source: SectorData | None):
        if self._dataset is None:
            return
        # Belt and braces, as in the save path: a read-only session does not
        # let the wheel emit, and the value it would change is in the dataset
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

        # Write back to the DICOM JSON tag FIRST; the wheel is repainted only once
        # the dataset actually holds the new value, so display and data cannot diverge.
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

