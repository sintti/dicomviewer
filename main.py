#!/usr/bin/env python3
"""DICOM Viewer - Tag browser and image viewer."""

import sys
import os
import re
import json
import math
import tempfile
from pathlib import Path

import numpy as np
import pydicom
from pydicom.sequence import Sequence
from pydicom.multival import MultiValue
import fitz  # PyMuPDF – PDF rendering

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTreeWidget, QTreeWidgetItem, QToolBar, QStatusBar, QFileDialog,
    QLineEdit, QLabel, QSizePolicy, QHeaderView, QMessageBox,
    QSplitter, QScrollArea, QPushButton, QSlider, QFrame,
    QDialog, QDialogButtonBox, QPlainTextEdit, QFormLayout, QTabWidget,
    QInputDialog
)
from PyQt6.QtCore import Qt, QSize, QSettings, pyqtSignal, QRectF
from PyQt6.QtGui import (
    QAction, QDragEnterEvent, QDropEvent, QFont, QFontDatabase, QIcon,
    QKeySequence, QPixmap, QImage,
    QPainter, QPen, QBrush, QColor
)


try:                                      # pydicom 3
    from pydicom.pixels import (
        apply_color_lut, apply_modality_lut, convert_color_space,
    )
    # pydicom 3's pixel backend decodes YBR_FULL/_422 straight to RGB
    # (pixel_array's as_rgb default); converting again would corrupt the colours.
    _DECODER_CONVERTS_YBR = True
except ImportError:                       # pydicom 2
    from pydicom.pixel_data_handlers.util import (
        apply_color_lut, apply_modality_lut, convert_color_space,
    )
    _DECODER_CONVERTS_YBR = False


def _monospace_font(point_size: int) -> QFont:
    """The platform's own fixed-pitch UI face at the given size.

    A specific macOS face was hardcoded here, which resolves to a proportional
    fallback on other platforms and misaligns every tag-value column.
    """
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    # Also state the intent on the request itself, so the substitution Qt picks
    # when the exact system face is unavailable is still a monospaced one.
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFixedPitch(True)
    font.setPointSize(point_size)
    return font


def _key_hint(sequence) -> str:
    """Render a shortcut in the platform's own key notation, e.g. " (Ctrl+O)"."""
    text = QKeySequence(sequence).toString(QKeySequence.SequenceFormat.NativeText)
    return f" ({text})" if text else ""


def _resource_path(name: str) -> str:
    """Resolve a bundled resource path for dev runs and frozen builds."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, name)


MAX_VALUE_LENGTH = 200
BINARY_VRS = {"OB", "OW", "OD", "OF", "OL", "OV", "UN"}
NUMERIC_VRS = {"DS", "FL", "FD", "IS", "SL", "SS", "UL", "US", "SV", "UV"}
NA_VALUE = "n/a"


def _is_na(v) -> bool:
    """Check whether a value represents a DICOM 'not available' marker."""
    return isinstance(v, str) and v.strip().lower() == "n/a"


# Extensions treated as DICOM for folder browsing. Extension-less files are also
# included, since many scanners write DICOM with no extension. Hidden dotfiles
# are skipped.
DICOM_EXTS = {".dcm", ".dicom"}


def _natural_key(name: str):
    """Sort key that orders file2 before file10 (number-aware).

    Splits on digit runs; numeric runs compare as integers, alphabetic runs
    compare case-folded.
    """
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", name)]


def _is_browsable(name: str) -> bool:
    """True if *name* should appear in the folder-browsing sibling list.

    Dotfiles are excluded; extension-less files and the DICOM_EXTS extensions
    (case-insensitive) are included; every other extension is excluded.
    """
    if name.startswith("."):
        return False
    ext = os.path.splitext(name)[1].lower()
    return ext == "" or ext in DICOM_EXTS


def _parse_sector_value(v):
    """Parse a sector value: returns float for numbers, NA_VALUE for n/a markers."""
    if _is_na(v):
        return NA_VALUE
    return _lenient_float(v)


# ── DICOM helpers ─────────────────────────────────────────────────────────────

def format_value(element) -> str:
    """Format a DICOM element value for display."""
    tag = element.tag

    if tag == (0x7FE0, 0x0010):
        try:
            size = len(element.value) if element.value else 0
        except Exception:
            size = 0
        return f"[Pixel Data: {size:,} bytes]"

    if element.VR in BINARY_VRS:
        try:
            size = len(element.value) if element.value else 0
        except Exception:
            size = 0
        return f"[Binary: {size:,} bytes]"

    if element.VR == "SQ":
        count = len(element.value) if element.value else 0
        return f"[Sequence: {count} item{'s' if count != 1 else ''}]"

    try:
        val = str(element.value)
    except Exception:
        val = "<unreadable>"

    if len(val) > MAX_VALUE_LENGTH:
        val = val[:MAX_VALUE_LENGTH] + "…"
    return val


def tag_str(tag) -> str:
    return f"({tag.group:04X},{tag.element:04X})"


def value_to_edit_str(value) -> str:
    """Format a DICOM element value for the edit field (backslash-separated for multi-value)."""
    if isinstance(value, MultiValue):
        return "\\".join(str(v) for v in value)
    return str(value) if value is not None else ""


def _lenient_float(v) -> float:
    """float() that also accepts ',' as a decimal separator (locale typo)."""
    if isinstance(v, str):
        return float(v.replace(",", "."))
    return float(v)


def _has_na(value) -> bool:
    """True if *value* is or contains an n/a marker."""
    if _is_na(value):
        return True
    if isinstance(value, (list, MultiValue)):
        return any(_is_na(v) for v in value)
    return False


def _set_element_value(element, value):
    """Assign *value* to a DICOM element, bypassing pydicom's strict
    numeric validation when the value is an n/a marker (devices use this
    for missing measurements in private tags)."""
    if element.VR in NUMERIC_VRS and _has_na(value):
        element._value = value
    else:
        element.value = value


def parse_edit_str(text: str, vr: str):
    """Parse edited text back into an appropriate Python value for the given VR."""
    parts = [p.strip() for p in text.split("\\")]
    if vr in {"DS", "FL", "FD"}:
        # DICOM only permits '.' as the decimal separator; accept ',' as a typo.
        # Devices may use "n/a" for missing values in private tags.
        converted = [NA_VALUE if _is_na(p) else _lenient_float(p) for p in parts if p]
    elif vr in {"IS", "SL", "SS", "UL", "US", "SV", "UV"}:
        # Same "n/a" allowance as the float VRs above: devices write it into
        # private integer tags too, and rejecting it there was inconsistent.
        converted = [NA_VALUE if _is_na(p) else int(p) for p in parts if p]
    else:
        converted = [p for p in parts]

    if not converted:
        return ""
    if len(converted) == 1:
        return converted[0]
    mv_type = str if any(_is_na(v) for v in converted) else type(converted[0])
    return MultiValue(mv_type, converted)


# ── Tag Edit Dialog ────────────────────────────────────────────────────────────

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
        form.addRow("Description:", QLabel(desc))
        layout.addLayout(form)

        is_pixel_data = self._element.tag == (0x7FE0, 0x0010)

        if is_pixel_data or vr in BINARY_VRS:
            try:
                size = len(self._element.value) if self._element.value else 0
            except Exception:
                size = 0
            lbl = QLabel(f"Binary data ({size:,} bytes) — not editable")
            lbl.setStyleSheet("color: gray;")
            layout.addWidget(lbl)

        elif vr == "SQ":
            layout.addWidget(QLabel("Sequence items as DICOM JSON (array of objects, one per item):"))
            self._edit_widget = QPlainTextEdit()
            self._edit_widget.setFont(_monospace_font(11))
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
            self._edit_widget.setFont(_monospace_font(12))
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
            text = self._edit_widget.text().strip()
            try:
                self._result_value = parse_edit_str(text, vr)
            except Exception as e:
                QMessageBox.warning(self, "Invalid Value", f"Could not parse value for VR {vr}:\n{e}")
                return

        self.accept()

    def get_result_value(self):
        return self._result_value


def _window_value(v) -> float | None:
    """First usable number from a WindowCenter/WindowWidth attribute, else None.

    Multi-valued windows are DICOM MultiValue/list; a bare ``str`` is not a
    conformant value here, so it is rejected rather than parsed (taking its first
    character, as an ``__iter__`` check would) or silently mis-read.
    """
    if isinstance(v, (MultiValue, list, tuple)):
        v = v[0] if len(v) else None
    if v is None or isinstance(v, (str, bytes)):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _palette_to_rgb8(arr: np.ndarray, ds) -> np.ndarray:
    """Expand PALETTE COLOR indices to an 8-bit RGB frame via the dataset's LUT."""
    rgb = apply_color_lut(arr, ds)
    if rgb.dtype == np.uint8:
        return rgb
    # 16-bit LUT entries. The descriptor's declared bit depth is unreliable in the
    # wild (files declare 16 while only populating the low byte), so scale by the
    # LUT's actual peak, which is correct for both conventions.
    peak = int(rgb.max()) if rgb.size else 0
    if peak > 255:
        rgb = rgb.astype(np.float32) * (255.0 / peak)
    return rgb.astype(np.uint8)


class _FramePixmaps:
    """Lazily windowed, per-frame pixmap cache.

    Windowing and encoding a frame is the expensive part of the display path, so
    frames are rendered on first access and kept. A window/level change replaces
    the whole cache, which means only the frame actually on screen is re-rendered
    rather than every frame in the series on every slider tick.

    Behaves as a read-only sequence of QPixmap so callers can index it directly.
    """

    def __init__(self, frames: list[np.ndarray], wc: float, ww: float, is_color: bool):
        self._frames = frames
        self._wc = wc
        self._ww = ww
        self._is_color = is_color
        self._cache: dict[int, QPixmap] = {}

    def __len__(self) -> int:
        return len(self._frames)

    def __getitem__(self, index: int) -> QPixmap:
        if index < 0:
            index += len(self._frames)
        if not 0 <= index < len(self._frames):
            raise IndexError(index)
        pixmap = self._cache.get(index)
        if pixmap is None:
            pixmap = array_to_qpixmap(
                self._frames[index], self._wc, self._ww, self._is_color)
            self._cache[index] = pixmap
        return pixmap


def array_to_qpixmap(arr: np.ndarray, wc: float, ww: float, is_color: bool) -> QPixmap:
    """Convert a numpy frame array to a QPixmap applying window/level for grayscale."""
    if is_color:
        arr8 = np.ascontiguousarray(arr.astype(np.uint8))
        h, w = arr8.shape[:2]
        if arr8.ndim != 3 or arr8.shape[2] != 3:
            raise ValueError(
                f"colour frame must be (H, W, 3), got shape {arr8.shape}")
        img = QImage(arr8.tobytes(), w, h, w * 3, QImage.Format.Format_RGB888)
    else:
        lo = wc - ww / 2.0
        hi = wc + ww / 2.0
        # float32 is ample for an 8-bit result and halves the intermediate buffers.
        scale = np.float32(255.0 / max(hi - lo, 1))
        arr_f = np.clip((arr.astype(np.float32) - np.float32(lo)) * scale, 0, 255)
        arr8 = np.ascontiguousarray(arr_f.astype(np.uint8))
        h, w = arr8.shape
        img = QImage(arr8.tobytes(), w, h, w, QImage.Format.Format_Grayscale8)

    return QPixmap.fromImage(img.copy())


# ── Tag Tree ──────────────────────────────────────────────────────────────────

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


# ── Image Panel ───────────────────────────────────────────────────────────────

class DicomImagePanel(QWidget):
    """Right-side panel that renders DICOM pixel data with frame navigation
    and window/level controls."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._raw_frames: list[np.ndarray] = []
        self._pixmaps: list[QPixmap] = []
        self._current_frame = 0
        self._is_color = False
        self._wc = 128.0
        self._ww = 256.0
        self._setup_ui()

    # ── Setup ─────────────────────────────────────────────────────────────────

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # ── Image scroll area ──
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(False)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)

        self._image_label = QLabel("Open a DICOM file\nto view its image")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setStyleSheet("color: gray; font-size: 13px;")
        self._scroll.setWidget(self._image_label)
        root.addWidget(self._scroll, stretch=1)

        # ── Frame navigation ──
        self._nav_widget = QWidget()
        nav = QHBoxLayout(self._nav_widget)
        nav.setContentsMargins(0, 0, 0, 0)

        self._prev_btn = QPushButton("◀  Prev")
        self._prev_btn.setFixedHeight(28)
        self._frame_label = QLabel("Frame 1 / 1")
        self._frame_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._next_btn = QPushButton("Next  ▶")
        self._next_btn.setFixedHeight(28)

        nav.addWidget(self._prev_btn)
        nav.addWidget(self._frame_label, stretch=1)
        nav.addWidget(self._next_btn)

        self._prev_btn.clicked.connect(self._prev_frame)
        self._next_btn.clicked.connect(self._next_frame)
        root.addWidget(self._nav_widget)
        self._nav_widget.setVisible(False)

        # ── Window / Level ──
        self._wl_widget = QWidget()
        wl = QVBoxLayout(self._wl_widget)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(2)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        wl.addWidget(sep)

        wc_row = QHBoxLayout()
        wc_lbl = QLabel("Center:")
        wc_lbl.setFixedWidth(46)
        self._wc_slider = QSlider(Qt.Orientation.Horizontal)
        self._wc_val_label = QLabel("128")
        self._wc_val_label.setFixedWidth(50)
        self._wc_val_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        wc_row.addWidget(wc_lbl)
        wc_row.addWidget(self._wc_slider)
        wc_row.addWidget(self._wc_val_label)
        wl.addLayout(wc_row)

        ww_row = QHBoxLayout()
        ww_lbl = QLabel("Width:")
        ww_lbl.setFixedWidth(46)
        self._ww_slider = QSlider(Qt.Orientation.Horizontal)
        self._ww_val_label = QLabel("256")
        self._ww_val_label.setFixedWidth(50)
        self._ww_val_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        ww_row.addWidget(ww_lbl)
        ww_row.addWidget(self._ww_slider)
        ww_row.addWidget(self._ww_val_label)
        wl.addLayout(ww_row)

        self._wc_slider.valueChanged.connect(self._on_wc_changed)
        self._ww_slider.valueChanged.connect(self._on_ww_changed)

        root.addWidget(self._wl_widget)
        self._wl_widget.setVisible(False)

    # ── Public API ────────────────────────────────────────────────────────────

    def _show_render_error(self, message: str):
        """Show an in-place message in the display area, leaving _raw_frames alone."""
        self._pixmaps = []
        self._current_frame = 0
        self._nav_widget.setVisible(False)
        self._wl_widget.setVisible(False)
        self._image_label.setPixmap(QPixmap())
        self._image_label.setText(message)
        self._image_label.setStyleSheet("color: gray; font-size: 13px;")

    def clear(self):
        self._raw_frames = []
        self._pixmaps = []
        self._current_frame = 0
        self._is_color = False
        self._image_label.setPixmap(QPixmap())
        self._image_label.setText("No image data")
        self._image_label.setStyleSheet("color: gray; font-size: 13px;")
        self._nav_widget.setVisible(False)
        self._wl_widget.setVisible(False)

    def load_dataset(self, ds):
        self.clear()

        # ── Encapsulated PDF takes priority ──
        if self._is_encapsulated_pdf(ds):
            self._load_pdf(ds)
            return

        # ── Decode pixel data ──
        try:
            arr = ds.pixel_array
        except Exception as e:
            self._image_label.setText(f"Cannot render image:\n{e}")
            return

        photometric = getattr(ds, "PhotometricInterpretation", "MONOCHROME2")
        if isinstance(photometric, bytes):
            photometric = photometric.decode()
        photometric = photometric.strip()

        self._is_color = photometric not in ("MONOCHROME1", "MONOCHROME2")

        # Modality LUT (Rescale Slope/Intercept) first, per the DICOM pipeline, so
        # every later step -- inversion, windowing, the sliders -- works in the
        # rescaled output units (Hounsfield for CT) the stored window refers to.
        if not self._is_color:
            try:
                arr = apply_modality_lut(arr, ds)
            except Exception:
                pass                      # no / invalid modality LUT: use stored values

        # PALETTE COLOR stores palette indices, not intensities. Expand them
        # through the LUT here or the renderer would paint the raw indices as grey.
        if photometric == "PALETTE COLOR":
            try:
                arr = _palette_to_rgb8(arr, ds)
            except Exception as e:
                self._image_label.setText(f"Cannot render image:\n{e}")
                return

        # Convert YBR colour space → RGB
        if photometric in ("YBR_FULL", "YBR_FULL_422") and not _DECODER_CONVERTS_YBR:
            try:
                arr = convert_color_space(arr, photometric, "RGB")
            except Exception as e:
                # Never fall through silently: un-converted YBR renders as
                # confident false colour, which is worse than no image at all.
                self._image_label.setText(f"Cannot render image:\n{e}")
                return

        # Invert MONOCHROME1 so bright = high value. Remember the pivot: the
        # dataset's window is expressed against the stored (un-inverted) values,
        # so it has to be reflected through the same pivot to stay meaningful.
        mono1_pivot = None
        if photometric == "MONOCHROME1":
            mono1_pivot = float(arr.max())
            arr = arr.max() - arr

        # ── Split into frames ──
        n_frames = getattr(ds, "NumberOfFrames", 1)
        try:
            n_frames = int(n_frames)
        except (TypeError, ValueError):
            n_frames = 1

        if n_frames > 1:
            if arr.ndim == 4:                       # (F, H, W, 3) colour
                self._raw_frames = [arr[i] for i in range(arr.shape[0])]
            elif arr.ndim == 3 and not self._is_color:  # (F, H, W) grayscale
                self._raw_frames = [arr[i] for i in range(arr.shape[0])]
            else:
                self._raw_frames = [arr]
        else:
            self._raw_frames = [arr]

        # ── Window / Level defaults ──
        if not self._is_color:
            wc = _window_value(getattr(ds, "WindowCenter", None))
            ww = _window_value(getattr(ds, "WindowWidth", None))
            if wc is not None and ww is not None:
                self._wc = mono1_pivot - wc if mono1_pivot is not None else wc
                self._ww = ww
            else:
                self._auto_window()
            self._init_wl_controls()
            self._wl_widget.setVisible(True)

        # ── Render & display ──
        try:
            self._rebuild_pixmaps()
        except Exception as e:
            # e.g. a 3-D array behind a declared NumberOfFrames of 1: the frame's
            # rank does not match its photometric interpretation. The decode and
            # the frame split did succeed, so _raw_frames is left as it is.
            self._show_render_error(f"Cannot render image:\n{e}")
            return
        self._nav_widget.setVisible(len(self._pixmaps) > 1)
        self._show_frame(0)

    # ── Internal helpers ──────────────────────────────────────────────────────

    # ── PDF support ───────────────────────────────────────────────────────────

    @staticmethod
    def _is_encapsulated_pdf(ds) -> bool:
        """Return True if the dataset is an encapsulated PDF DICOM."""
        # Standard Encapsulated PDF Storage SOP Class UID
        sop = str(getattr(ds, "SOPClassUID", ""))
        if sop == "1.2.840.10008.5.1.4.1.1.104.1":
            return True
        # Fallback: check MIME type tag (0042,0012)
        mime = str(getattr(ds, "MIMETypeOfEncapsulatedDocument", "")).lower()
        if "pdf" in mime:
            return True
        # Fallback: check raw encapsulated document magic bytes
        doc = getattr(ds, "EncapsulatedDocument", None)
        if doc is not None:
            try:
                return bytes(doc)[:4] == b"%PDF"
            except Exception:
                pass
        return False

    def _load_pdf(self, ds):
        """Render every page of an encapsulated PDF as a frame."""
        try:
            pdf_bytes = bytes(ds.EncapsulatedDocument)
        except Exception as e:
            self._image_label.setText(f"Cannot extract PDF data:\n{e}")
            return

        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        except Exception as e:
            self._image_label.setText(f"Cannot open PDF:\n{e}")
            return

        self._is_color = True
        scale = fitz.Matrix(2.0, 2.0)  # 2× for crisp rendering

        failed: list[int] = []
        try:
            for number, page in enumerate(doc, start=1):
                try:
                    pix = page.get_pixmap(matrix=scale, alpha=False)
                    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                        pix.h, pix.w, 3)
                except Exception:
                    failed.append(number)
                    continue
                self._raw_frames.append(arr.copy())
        finally:
            doc.close()      # never leak the MuPDF document, whatever happens above

        if failed:
            # Frame numbers would no longer line up with page numbers, so show what
            # went wrong rather than a silently incomplete document.
            pages = ", ".join(str(n) for n in failed)
            self.clear()
            self._image_label.setText(
                f"Could not render PDF page(s): {pages}.")
            return

        if not self._raw_frames:
            self._image_label.setText("PDF contains no renderable pages.")
            return

        self._rebuild_pixmaps()
        self._nav_widget.setVisible(len(self._pixmaps) > 1)
        self._show_frame(0)

    # ── Window / Level ────────────────────────────────────────────────────────

    def _auto_window(self):
        if self._raw_frames:
            f = self._raw_frames[0]
            lo, hi = float(f.min()), float(f.max())   # no cast: only min/max is read
            self._wc = (lo + hi) / 2.0
            self._ww = max(hi - lo, 1.0)

    def _init_wl_controls(self):
        wc_int = int(round(self._wc))
        ww_int = max(1, int(round(self._ww)))
        span = max(ww_int * 3, 1000)

        self._wc_slider.blockSignals(True)
        self._ww_slider.blockSignals(True)
        self._wc_slider.setRange(wc_int - span, wc_int + span)
        self._wc_slider.setValue(wc_int)
        self._ww_slider.setRange(1, ww_int * 4 if ww_int > 0 else 4000)
        self._ww_slider.setValue(ww_int)
        self._wc_val_label.setText(str(wc_int))
        self._ww_val_label.setText(str(ww_int))
        self._wc_slider.blockSignals(False)
        self._ww_slider.blockSignals(False)

    def _rebuild_pixmaps(self):
        self._pixmaps = _FramePixmaps(
            self._raw_frames, self._wc, self._ww, self._is_color)
        if self._raw_frames:
            # Render the visible frame eagerly so a frame the renderer cannot
            # handle is reported by the caller's guard here, rather than later
            # from a paint path where there is nowhere to report it.
            self._pixmaps[min(self._current_frame, len(self._raw_frames) - 1)]

    def _show_frame(self, index: int):
        if not self._pixmaps:
            return
        self._current_frame = max(0, min(index, len(self._pixmaps) - 1))
        n = len(self._pixmaps)
        self._frame_label.setText(f"Frame {self._current_frame + 1} / {n}")
        self._prev_btn.setEnabled(self._current_frame > 0)
        self._next_btn.setEnabled(self._current_frame < n - 1)
        self._update_display()

    def _update_display(self):
        if not self._pixmaps:
            return
        pixmap = self._pixmaps[self._current_frame]
        avail = self._scroll.viewport().size()
        scaled = pixmap.scaled(
            avail,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._image_label.setText("")
        self._image_label.setStyleSheet("")
        self._image_label.setPixmap(scaled)
        self._image_label.resize(scaled.size())

    def _prev_frame(self):
        self._show_frame(self._current_frame - 1)

    def _next_frame(self):
        self._show_frame(self._current_frame + 1)

    def _on_wc_changed(self, value: int):
        self._wc = float(value)
        self._wc_val_label.setText(str(value))
        self._rebuild_pixmaps()
        self._update_display()

    def _on_ww_changed(self, value: int):
        self._ww = float(max(1, value))
        self._ww_val_label.setText(str(value))
        self._rebuild_pixmaps()
        self._update_display()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_display()


# ── Sector Visualization ─────────────────────────────────────────────────────

class _SectorBase(QWidget):
    """Base class for sector wheel widgets."""

    TITLE = ""
    N = 0
    SECTOR_COLOR = QColor(62, 98, 132)
    SECTOR_EMPTY_COLOR = QColor(45, 45, 45)

    sector_clicked = pyqtSignal(int)   # emits sector index on left-click

    def __init__(self, parent=None):
        super().__init__(parent)
        self._values: list = [None] * self.N
        self.setMinimumSize(160, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_values(self, values: list):
        self._values = list(values[: self.N])
        while len(self._values) < self.N:
            self._values.append(None)
        self.update()

    def clear(self):
        self._values = [None] * self.N
        self.update()

    def _color(self, i: int) -> QColor:
        v = self._values[i] if i < len(self._values) else None
        return self.SECTOR_COLOR if v is not None else self.SECTOR_EMPTY_COLOR

    def _geometry(self):
        """Return (cx, cy, r, title_h) for the current widget size."""
        title_h = 20
        m = 8
        side = min(self.width() - m * 2, self.height() - m * 2 - title_h)
        r = side // 2
        cx = self.width() // 2
        cy = title_h + m + r
        return cx, cy, r, title_h

    def _draw_title(self, p: QPainter, w: int, title_h: int):
        p.setPen(QColor(190, 190, 190))
        f = QFont()
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.drawText(0, 0, w, title_h, Qt.AlignmentFlag.AlignCenter, self.TITLE)

    def _draw_label(self, p: QPainter, cx: int, cy: int, r: int,
                    frac: float, angle_deg: float, text: str, color: QColor):
        """Draw a text label centred at (frac*r) from centre along angle_deg."""
        a = math.radians(angle_deg)
        tx = cx + frac * r * math.cos(a)
        ty = cy - frac * r * math.sin(a)
        p.setPen(color)
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        p.drawText(
            QRectF(tx - tw / 2 - 2, ty - th / 2, tw + 4, th),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )


class RNFL12Widget(_SectorBase):
    """12-sector RNFL thickness wheel (clock-face, CW from 12 o'clock).

    Sector order (sector 0 = 12→1 o'clock, clockwise):
        S, SN, NS, N, NI, IN, I, IT, TI, T, TS, ST
    Matches Topcon TSNIT JSON keys 12_S … 12_ST.
    """

    TITLE = "RNFL-12"
    N = 12
    # Abbreviated anatomical labels, clockwise from 12 o'clock
    SECTOR_LABELS = ["S", "SN", "NS", "N", "NI", "IN", "I", "IT", "TI", "T", "TS", "ST"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total: float | None = None
        self._sector_labels: list[str] = list(self.SECTOR_LABELS)

    def set_total(self, value: float | None):
        self._total = value
        self.update()

    def set_sector_labels(self, labels: list[str]):
        self._sector_labels = list(labels[: self.N])
        while len(self._sector_labels) < self.N:
            self._sector_labels.append("")
        self.update()

    def clear(self):
        super().clear()
        self._total = None
        self._sector_labels = list(self.SECTOR_LABELS)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        cx, cy, r, _ = self._geometry()
        dx = event.position().x() - cx
        dy = event.position().y() - cy
        if math.hypot(dx, dy) > r:
            return
        # atan2(-dy, dx) gives Qt CCW angle from 3 o'clock; convert to CW from top
        clock = (90 - math.degrees(math.atan2(-dy, dx)) + 360) % 360
        # Sectors are centred at hour positions; boundaries at half-hours (+15° offset)
        self.sector_clicked.emit(int((clock + 15) / 30) % self.N)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy, r, th = self._geometry()
        self._draw_title(p, self.width(), th)

        if r < 10:
            p.end()
            return

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        # Draw 12 pie sectors, each centred on its clock-hour position.
        # Offset +15° (CCW) so sector boundaries fall at half-hour marks.
        # e.g. I is centred at 6 o'clock → spans 5:30–6:30.
        for i in range(self.N):
            start_16 = int((105 - i * 30) * 16)  # Qt CCW from 3 o'clock
            span_16 = int(-30 * 16)               # negative = clockwise
            p.setBrush(QBrush(self._color(i)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPie(rect.toRect(), start_16, span_16)

        # Dividing lines at half-hour marks
        pen = QPen(QColor(255, 255, 255, 140))
        pen.setWidthF(0.8)
        p.setPen(pen)
        for i in range(self.N):
            a = math.radians(105 - i * 30)
            p.drawLine(cx, cy, int(cx + r * math.cos(a)), int(cy - r * math.sin(a)))

        # Outer ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(120, 120, 120), 1))
        p.drawEllipse(rect)

        if r >= 30:
            for i in range(self.N):
                center_deg = 90 - i * 30  # sector centre = exact hour position

                # Sector label near outer edge
                lbl_name = self._sector_labels[i] if i < len(self._sector_labels) else ""
                if lbl_name:
                    fn = QFont()
                    fn.setPixelSize(max(5, r // 11))
                    fn.setBold(True)
                    p.setFont(fn)
                    self._draw_label(p, cx, cy, r, 0.80, center_deg,
                                     lbl_name, QColor(255, 255, 255, 200))

                # Numeric value at mid-radius
                v = self._values[i] if i < len(self._values) else None
                if v is not None:
                    fv = QFont()
                    fv.setPixelSize(max(7, r // 8))
                    p.setFont(fv)
                    vlbl = f"{v:.0f}" if isinstance(v, (int, float)) else str(v)
                    self._draw_label(p, cx, cy, r, 0.56, center_deg,
                                     vlbl, QColor(255, 255, 255))

        p.end()


class Macula6Widget(_SectorBase):
    """6-sector Macula GCL wheel with S/NS/NI/I/TI/TS labels and fovea circle."""

    TITLE = "Macula-6"
    N = 6
    LABELS = ["S", "NS", "NI", "I", "TI", "TS"]
    # (Qt startAngle °, spanAngle °) — CCW from 3 o'clock, positive = CCW
    SECTORS = [
        (60, 60),   # S   — 11→1 o'clock
        (0, 60),    # NS  — 1→3 o'clock
        (300, 60),  # NI  — 3→5 o'clock
        (240, 60),  # I   — 5→7 o'clock
        (180, 60),  # TI  — 7→9 o'clock
        (120, 60),  # TS  — 9→11 o'clock
    ]
    # Centre angle for each sector label (Qt CCW degrees)
    LABEL_ANG = [90, 30, 330, 270, 210, 150]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total: float | None = None

    def set_total(self, value: float | None):
        self._total = value
        self.update()

    def clear(self):
        super().clear()
        self._total = None

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        cx, cy, r, _ = self._geometry()
        ir = max(6, int(r * 0.20))
        dx = event.position().x() - cx
        dy = event.position().y() - cy
        d = math.hypot(dx, dy)
        if d > r or d <= ir:   # outside ring or inside fovea
            return
        clock = (90 - math.degrees(math.atan2(-dy, dx)) + 360) % 360
        # Sector boundaries at 30°, 90°, 150°, 210°, 270°, 330° CW from top
        self.sector_clicked.emit(int((clock + 30) / 60) % self.N)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy, r, th = self._geometry()
        self._draw_title(p, self.width(), th)

        if r < 10:
            p.end()
            return

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        # Sectors
        for i, (start, span) in enumerate(self.SECTORS):
            p.setBrush(QBrush(self._color(i)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPie(rect.toRect(), start * 16, span * 16)

        # Dividing lines at sector boundaries
        pen = QPen(QColor(255, 255, 255, 140))
        pen.setWidthF(0.8)
        p.setPen(pen)
        for start, _ in self.SECTORS:
            a = math.radians(start)
            p.drawLine(cx, cy, int(cx + r * math.cos(a)), int(cy - r * math.sin(a)))

        # Outer ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(120, 120, 120), 1))
        p.drawEllipse(rect)

        # Inner fovea circle (~17 % of r, matching SVG ratio 5/29)
        ir = max(6, int(r * 0.20))
        inner_rect = QRectF(cx - ir, cy - ir, ir * 2, ir * 2)
        p.setBrush(QBrush(QColor(42, 42, 42)))
        p.setPen(QPen(QColor(200, 200, 200, 160), 0.8))
        p.drawEllipse(inner_rect)

        # Total value inside fovea circle
        if self._total is not None:
            ft = QFont()
            ft.setPixelSize(max(6, ir * 2 // 3))
            ft.setBold(True)
            p.setFont(ft)
            p.setPen(QColor(220, 220, 220))
            tlbl = f"{self._total:.0f}" if isinstance(self._total, (int, float)) else str(self._total)
            p.drawText(
                QRectF(cx - ir, cy - ir, ir * 2, ir * 2),
                Qt.AlignmentFlag.AlignCenter,
                tlbl,
            )

        if r >= 30:
            for i, la in enumerate(self.LABEL_ANG):
                # Sector abbreviation near outer edge
                fn = QFont()
                fn.setPixelSize(max(6, r // 9))
                fn.setBold(True)
                p.setFont(fn)
                self._draw_label(p, cx, cy, r, 0.76, la,
                                 self.LABELS[i], QColor(255, 255, 255, 220))

                # Value between label and fovea
                v = self._values[i] if i < len(self._values) else None
                if v is not None:
                    fv = QFont()
                    fv.setPixelSize(max(7, r // 7))
                    p.setFont(fv)
                    vlbl = f"{v:.1f}" if isinstance(v, float) else str(v)
                    self._draw_label(p, cx, cy, r, 0.50, la, vlbl, QColor(255, 255, 255))

        p.end()


# ── Sector Configuration Dialog ───────────────────────────────────────────────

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


# ── Sector Panel ──────────────────────────────────────────────────────────────

class SectorPanel(QWidget):
    """Panel with RNFL-12 and Macula-6 sector wheels + in-place sector editing."""

    data_modified = pyqtSignal()   # emitted whenever a sector value is saved

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dataset = None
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
            setattr(self, attr + "_widget", widget)
            root.addWidget(widget, stretch=1)

            info = QLabel()
            info.setStyleSheet("color: #888; font-size: 10px;")
            info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            info.setWordWrap(True)
            setattr(self, attr + "_info", info)
            root.addWidget(info)

        self._rnfl_widget.sector_clicked.connect(self._on_rnfl_sector_clicked)
        self._macula_widget.sector_clicked.connect(self._on_macula_sector_clicked)

    def load_dataset(self, ds) -> bool:
        """Populate both wheels from ds.  Returns True if any data was found."""
        self._dataset = ds
        self._rnfl_widget.clear()
        self._macula_widget.clear()
        self._rnfl_info.setText("")
        self._macula_info.setText("")
        self._macula_item_idx = None
        self._macula_json_keys = []
        self._rnfl_item_idx = None
        self._rnfl_json_keys = []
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
            data = json.loads(bytes(raw).decode() if was_bytes else raw)
            data[json_keys[sector_idx]] = str(new_val)
            payload = json.dumps(data)
            json_elem.value = payload.encode() if was_bytes else payload
        except Exception as e:
            QMessageBox.warning(self, "Save Failed", f"Could not update DICOM tag:\n{e}")
            return

        new_values = list(widget._values)
        new_values[sector_idx] = new_val
        widget.set_values(new_values)
        self.data_modified.emit()

    @staticmethod
    def _try_auto_macula(ds):
        """
        Scan (3F93,101F) items for Macula6 JSON.
        Returns (vals, total, desc, item_idx, json_keys) or 5×None.
        """
        try:
            seq_elem = ds[0x3F93, 0x101F]
        except (KeyError, TypeError):
            return None, None, None, None, None

        seq = seq_elem.value
        if not seq:
            return None, None, None, None, None

        labels = Macula6Widget.LABELS   # ["S","NS","NI","I","TI","TS"]
        idxs = [2] + [i for i in range(len(seq)) if i != 2]

        for idx in idxs:
            if idx >= len(seq):
                continue
            item = seq[idx]
            try:
                json_elem = item[0x3F93, 0x1023]
            except (KeyError, TypeError):
                continue
            try:
                raw = json_elem.value
                data = json.loads(raw if isinstance(raw, str) else raw.decode())
            except Exception:
                continue
            if not all(k in data for k in labels):
                continue

            try:
                vals = [_parse_sector_value(data[k]) for k in labels]
                total_raw = data.get("Total")
                total = _parse_sector_value(total_raw) if total_raw is not None else None
            except (ValueError, TypeError):
                continue
            try:
                layer = str(item[0x3F93, 0x1021].value).strip()
            except (KeyError, TypeError):
                layer = "Macula6"
            if total is None:
                total_str = ""
            elif _is_na(total):
                total_str = "  ·  Total: n/a"
            else:
                total_str = f"  ·  Total: {total:.0f} µm"
            return vals, total, f"{layer}{total_str}", idx, labels

        return None, None, None, None, None

    @staticmethod
    def _try_auto_rnfl(ds):
        """
        Read RNFL-12 sectors from the TSNIT/RNFL item in (3F93,101F).
        Returns (vals, total, display_labels, desc, item_idx, json_keys) or 6×None.
        """
        KEYS_CW = [
            "12_S", "12_SN", "12_NS", "12_N", "12_NI", "12_IN",
            "12_I", "12_IT", "12_TI", "12_T", "12_TS", "12_ST",
        ]
        LABELS = [k.replace("12_", "") for k in KEYS_CW]

        try:
            seq_elem = ds[0x3F93, 0x101F]
        except (KeyError, TypeError):
            return None, None, None, None, None, None

        seq = seq_elem.value
        if not seq:
            return None, None, None, None, None, None

        for idx in range(len(seq)):
            item = seq[idx]
            try:
                t1020 = str(item[0x3F93, 0x1020].value).strip()
                t1021 = str(item[0x3F93, 0x1021].value).strip()
            except (KeyError, TypeError):
                continue
            if t1020 != "TSNIT" or t1021 != "RNFL":
                continue
            try:
                json_elem = item[0x3F93, 0x1023]
            except (KeyError, TypeError):
                continue
            try:
                raw = json_elem.value
                data = json.loads(raw if isinstance(raw, str) else raw.decode())
            except Exception:
                continue
            if not all(k in data for k in KEYS_CW):
                continue

            try:
                vals = [_parse_sector_value(data[k]) for k in KEYS_CW]
                total_raw = data.get("Total")
                total = _parse_sector_value(total_raw) if total_raw is not None else None
            except (ValueError, TypeError):
                continue
            if total is None:
                total_str = ""
            elif _is_na(total):
                total_str = "  ·  Total: n/a"
            else:
                total_str = f"  ·  Total: {total:.0f} µm"
            return vals, total, LABELS, f"RNFL{total_str}", idx, KEYS_CW

        return None, None, None, None, None, None


# ── Main Window ───────────────────────────────────────────────────────────────

class DicomViewerApp(QMainWindow):
    APP_NAME = "DICOM Viewer"
    MAX_RECENT = 10

    def __init__(self):
        super().__init__()
        self.settings = QSettings("DicomViewer", "DicomViewer")
        self.current_file: str | None = None
        self._dataset = None
        self._modified = False
        # Sibling DICOM files in the current file's folder, for ◀ ▶ browsing
        self._folder_files: list[str] = []
        self._folder_index: int = -1
        self._setup_ui()
        self._setup_menus()
        self._setup_toolbar()
        self._restore_geometry()
        self.setAcceptDrops(True)

    # ── UI Setup ──────────────────────────────────────────────────────────────

    def _setup_ui(self):
        self.setWindowTitle(self.APP_NAME)
        self.setMinimumSize(1100, 650)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Horizontal splitter: tag tree (left) | image panel (right)
        self._splitter = QSplitter(Qt.Orientation.Horizontal)

        self.tag_tree = DicomTagTree()
        self.tag_tree.edit_requested.connect(self._on_edit_requested)
        self._splitter.addWidget(self.tag_tree)

        # Right side: tabbed view (Image / Sector Analysis)
        self._right_tabs = QTabWidget()

        self.image_panel = DicomImagePanel()
        self._right_tabs.addTab(self.image_panel, "Image")

        self._sector_panel = SectorPanel()
        self._sector_panel.data_modified.connect(self._mark_modified)
        self._right_tabs.addTab(self._sector_panel, "Sector Analysis")

        self._splitter.addWidget(self._right_tabs)

        # Default ratio 40 / 60
        self._splitter.setStretchFactor(0, 2)
        self._splitter.setStretchFactor(1, 3)

        layout.addWidget(self._splitter)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel()
        self.status_bar.addWidget(self.status_label)

        self._show_placeholder()

    def _show_placeholder(self):
        self.tag_tree.clear()
        placeholder = QTreeWidgetItem(["Open a DICOM file to view its tags", "", "", ""])
        placeholder.setForeground(0, self.tag_tree.palette().mid())
        self.tag_tree.invisibleRootItem().addChild(placeholder)

    def _setup_menus(self):
        menubar = self.menuBar()

        # File
        file_menu = menubar.addMenu("&File")

        open_action = QAction("&Open…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_action)

        file_menu.addSeparator()
        self.recent_menu = file_menu.addMenu("Open &Recent")
        self._update_recent_menu()

        file_menu.addSeparator()
        self.save_action = QAction("&Save", self)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_action.triggered.connect(self.save_file)
        self.save_action.setEnabled(False)
        file_menu.addAction(self.save_action)

        self.save_as_action = QAction("Save &As…", self)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.save_as_action.triggered.connect(self.save_file_as)
        self.save_as_action.setEnabled(False)
        file_menu.addAction(self.save_as_action)

        file_menu.addSeparator()
        clear_recent = QAction("Clear Recent Files", self)
        clear_recent.triggered.connect(self._clear_recent)
        file_menu.addAction(clear_recent)

        file_menu.addSeparator()
        close_action = QAction("&Close Window", self)
        close_action.setShortcut(QKeySequence.StandardKey.Close)
        close_action.triggered.connect(self.close)
        file_menu.addAction(close_action)

        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self._quit)
        file_menu.addAction(quit_action)

        # View
        view_menu = menubar.addMenu("&View")

        expand_all = QAction("Expand All", self)
        expand_all.setShortcut("Ctrl+Right")
        expand_all.triggered.connect(self.tag_tree.expandAll)
        view_menu.addAction(expand_all)

        collapse_all = QAction("Collapse All", self)
        collapse_all.setShortcut("Ctrl+Left")
        collapse_all.triggered.connect(self.tag_tree.collapseAll)
        view_menu.addAction(collapse_all)

    def _setup_toolbar(self):
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        self.addToolBar(toolbar)

        open_btn = QAction("Open…", self)
        open_btn.setToolTip(
            "Open DICOM file" + _key_hint(QKeySequence.StandardKey.Open))
        open_btn.triggered.connect(self.open_file_dialog)
        toolbar.addAction(open_btn)

        toolbar.addSeparator()

        # Browse between DICOM files in the same folder
        self.prev_action = QAction("◀", self)
        self.prev_action.setToolTip(
            "Previous file in folder" + _key_hint("Alt+Left"))
        self.prev_action.setShortcut("Alt+Left")
        self.prev_action.setEnabled(False)
        self.prev_action.triggered.connect(lambda: self._navigate(-1))
        toolbar.addAction(self.prev_action)

        self.nav_label = QLabel("")
        self.nav_label.setMinimumWidth(64)
        self.nav_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nav_label.setToolTip("Position of the open file within its folder")
        toolbar.addWidget(self.nav_label)

        self.next_action = QAction("▶", self)
        self.next_action.setToolTip(
            "Next file in folder" + _key_hint("Alt+Right"))
        self.next_action.setShortcut("Alt+Right")
        self.next_action.setEnabled(False)
        self.next_action.triggered.connect(lambda: self._navigate(1))
        toolbar.addAction(self.next_action)

        toolbar.addSeparator()

        toolbar.addWidget(QLabel(" Filter: "))

        self.filter_box = QLineEdit()
        self.filter_box.setPlaceholderText("Tag, name, or value…")
        self.filter_box.setClearButtonEnabled(True)
        self.filter_box.setMinimumWidth(250)
        self.filter_box.textChanged.connect(self._on_filter_changed)
        toolbar.addWidget(self.filter_box)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

    # ── File Opening ──────────────────────────────────────────────────────────

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open DICOM File", "",
            "DICOM Files (*.dcm *.DCM *.dicom *.DICOM);;All Files (*)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str):
        path = str(Path(path).resolve())
        if not os.path.isfile(path):
            QMessageBox.warning(self, "File Not Found", f"Could not find:\n{path}")
            return

        # Every way of switching files funnels through here, so this is the single
        # place the unsaved-edit guard has to run. It no-ops when nothing is dirty.
        if not self._confirm_discard_if_modified():
            return

        try:
            ds = pydicom.dcmread(path, force=True)
        except Exception as e:
            QMessageBox.critical(self, "Error Reading File", f"Could not read DICOM file:\n{e}")
            return

        self.current_file = path
        self._dataset = ds
        self._modified = False
        filename = os.path.basename(path)
        self.setWindowTitle(f"{filename} — {self.APP_NAME}")

        self.filter_box.blockSignals(True)
        self.filter_box.clear()
        self.filter_box.blockSignals(False)

        self.tag_tree.populate(ds)
        self.image_panel.load_dataset(ds)
        has_sector_data = self._sector_panel.load_dataset(ds)
        # Show whichever tab is more useful for this file
        self._right_tabs.setCurrentIndex(1 if has_sector_data else 0)

        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)

        file_size = os.path.getsize(path)
        tag_count = len(ds)
        self.status_label.setText(
            f"{path}   |   {file_size:,} bytes   |   {tag_count} top-level tags"
        )
        self._add_to_recent(path)
        self._scan_folder(path)

    # ── Folder Browsing (◀ ▶) ───────────────────────────────────────────────────

    # Kept as thin delegators to the module-level free functions so existing
    # call sites and tests that target either form keep working. (DICOM_EXTS
    # itself now lives only at module scope, next to _is_browsable/_natural_key.)
    _natural_key = staticmethod(_natural_key)

    def _is_browsable(self, name: str) -> bool:
        return _is_browsable(name)

    def _scan_folder(self, path: str):
        """Build the sorted list of sibling DICOM files and locate `path` in it."""
        folder = os.path.dirname(path)
        try:
            names = os.listdir(folder)
        except OSError:
            self._folder_files = [path]
            self._folder_index = 0
            self._update_nav_state()
            return

        files = [
            os.path.join(folder, n) for n in names
            if self._is_browsable(n) and os.path.isfile(os.path.join(folder, n))
        ]
        if path not in files:
            # The open file has an unusual extension — include it anyway.
            files.append(path)
        files.sort(key=lambda p: self._natural_key(os.path.basename(p)))

        self._folder_files = files
        try:
            self._folder_index = files.index(path)
        except ValueError:
            self._folder_index = -1
        self._update_nav_state()

    def _update_nav_state(self):
        n = len(self._folder_files)
        self.prev_action.setEnabled(self._folder_index > 0)
        self.next_action.setEnabled(0 <= self._folder_index < n - 1)
        if n and self._folder_index >= 0:
            self.nav_label.setText(f"{self._folder_index + 1} / {n}")
        else:
            self.nav_label.setText("")

    def _navigate(self, delta: int):
        if not self._folder_files:
            return
        new_index = self._folder_index + delta
        if not (0 <= new_index < len(self._folder_files)):
            return
        self.load_file(self._folder_files[new_index])   # guard runs inside load_file

    def _confirm_discard_if_modified(self) -> bool:
        """Prompt to save/discard unsaved edits. Returns False to cancel the switch."""
        if not self._modified:
            return True
        resp = QMessageBox.question(
            self, "Unsaved Changes",
            "You have unsaved changes to this file.\nSave before switching?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if resp == QMessageBox.StandardButton.Cancel:
            return False
        if resp == QMessageBox.StandardButton.Save:
            self.save_file()
            # Abort the switch if the save was cancelled or failed.
            return not self._modified
        return True  # Discard

    # ── Filter ────────────────────────────────────────────────────────────────

    def _on_filter_changed(self, text: str):
        self.tag_tree.filter(text)

    # ── Tag Editing ───────────────────────────────────────────────────────────

    def _on_edit_requested(self, element, tree_item: QTreeWidgetItem):
        dlg = TagEditDialog(element, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        new_value = dlg.get_result_value()
        _set_element_value(element, new_value)

        # Refresh the Value column in the tree
        tree_item.setText(3, format_value(element))

        # For SQ, rebuild children so the tree reflects structural changes
        if element.VR == "SQ":
            # Remove old child nodes
            while tree_item.childCount():
                tree_item.removeChild(tree_item.child(0))
            # Re-populate children
            if element.value:
                for i, seq_item in enumerate(element.value):
                    seq_node = QTreeWidgetItem([f"Item {i}", "", "", ""])
                    seq_node.setForeground(0, self.tag_tree.palette().mid())
                    tree_item.addChild(seq_node)
                    self.tag_tree.populate(seq_item, seq_node)
            tree_item.setExpanded(True)

        # The edited value may no longer match the active filter (or may now
        # match it), so re-apply the filter against the refreshed row.
        self.tag_tree.reapply_filter()

        self._mark_modified()

    def _mark_modified(self):
        self._modified = True
        if self.current_file:
            filename = os.path.basename(self.current_file)
            self.setWindowTitle(f"• {filename} — {self.APP_NAME}")

    # ── Save ──────────────────────────────────────────────────────────────────

    def save_file(self):
        if self._dataset is None:
            return
        if not self.current_file:
            self.save_file_as()
            return
        if not self._modified:
            return      # nothing to write; do not rewrite the original for no reason
        self._write_dataset(self.current_file)

    def save_file_as(self):
        if self._dataset is None:
            return
        default = self.current_file or ""
        path, _ = QFileDialog.getSaveFileName(
            self, "Save DICOM File As", default,
            "DICOM Files (*.dcm *.dicom);;All Files (*)"
        )
        if path:
            self._write_dataset(path)

    def _write_dataset(self, path: str):
        previous_file = self.current_file
        # Write to a temp file alongside the target, then atomically replace it, so a
        # failure part-way through encoding can never truncate the original file.
        directory = os.path.dirname(os.path.abspath(path))
        try:
            fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".dcmsave-", suffix=".tmp")
            os.close(fd)
        except Exception as e:
            QMessageBox.critical(self, "Save Failed", f"Could not create temp file:\n{e}")
            return

        try:
            self._dataset.save_as(tmp_path)
            # mkstemp creates the temp 0600; carry the target's own mode across so a
            # save does not silently tighten permissions on an existing file.
            if os.path.exists(path):
                try:
                    os.chmod(tmp_path, os.stat(path).st_mode & 0o7777)
                except OSError:
                    pass
            os.replace(tmp_path, path)
        except Exception as e:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            QMessageBox.critical(self, "Save Failed", f"Could not save file:\n{e}")
            return

        folder_changed = os.path.dirname(path) != os.path.dirname(previous_file or "")
        self.current_file = path
        self._modified = False
        filename = os.path.basename(path)
        self.setWindowTitle(f"{filename} — {self.APP_NAME}")
        file_size = os.path.getsize(path)
        tag_count = len(self._dataset)
        self.status_label.setText(
            f"{path}   |   {file_size:,} bytes   |   {tag_count} top-level tags"
        )
        self._add_to_recent(path)
        if folder_changed:
            # Save As into another directory: the sibling list and the prev/next
            # targets still describe the directory we came from.
            self._scan_folder(path)

    # ── Recent Files ──────────────────────────────────────────────────────────

    def _get_recent(self) -> list[str]:
        return self.settings.value("recent_files", [], type=list)

    def _add_to_recent(self, path: str):
        recent = self._get_recent()
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        recent = [p for p in recent if os.path.isfile(p)][:self.MAX_RECENT]
        self.settings.setValue("recent_files", recent)
        self._update_recent_menu()

    def _clear_recent(self):
        self.settings.setValue("recent_files", [])
        self._update_recent_menu()

    def _update_recent_menu(self):
        self.recent_menu.clear()
        recent = self._get_recent()
        if not recent:
            empty = QAction("(No recent files)", self)
            empty.setEnabled(False)
            self.recent_menu.addAction(empty)
            return
        for path in recent:
            action = QAction(os.path.basename(path), self)
            action.setToolTip(path)
            action.setData(path)
            action.triggered.connect(lambda checked, p=path: self.load_file(p))
            self.recent_menu.addAction(action)

    # ── Drag & Drop ───────────────────────────────────────────────────────────

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls and urls[0].isLocalFile():
                event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if urls:
            self.load_file(urls[0].toLocalFile())

    # ── Window State ──────────────────────────────────────────────────────────

    def _restore_geometry(self):
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.resize(1400, 800)

        splitter_state = self.settings.value("splitter_state")
        if splitter_state:
            self._splitter.restoreState(splitter_state)
        else:
            # Initial 40 / 60 split
            total = self.width()
            self._splitter.setSizes([int(total * 0.4), int(total * 0.6)])

    def _save_session_layout(self):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter_state", self._splitter.saveState())

    def _quit(self):
        """File -> Quit: end the event loop, but not before saving the session.

        Quit must end the event loop rather than close the window -- on macOS the
        window is closable without quitting. It therefore never reaches
        closeEvent, so the layout write and the unsaved-edit guard are done here.
        """
        if not self._confirm_discard_if_modified():
            return
        self._save_session_layout()
        QApplication.instance().quit()

    def closeEvent(self, event):
        if not self._confirm_discard_if_modified():
            event.ignore()
            return
        self._save_session_layout()
        super().closeEvent(event)


# ── Application ───────────────────────────────────────────────────────────────

class DicomApplication(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self._window: DicomViewerApp | None = None

    def set_window(self, window: DicomViewerApp):
        self._window = window

    def event(self, event):
        from PyQt6.QtCore import QEvent
        if event.type() == QEvent.Type.FileOpen:
            path = event.file()
            if self._window and path:
                self._window.load_file(path)
            return True
        # macOS: reopen the window when the user clicks the Dock icon
        # (or otherwise activates the app) while the window is hidden.
        if event.type() == QEvent.Type.ApplicationActivate and self._window:
            if not self._window.isVisible():
                self._window.show()
            self._window.raise_()
            self._window.activateWindow()
        return super().event(event)


def main():
    app = DicomApplication(sys.argv)
    app.setApplicationName("DicomViewer")
    app.setOrganizationName("DicomViewer")
    app.setApplicationDisplayName("DICOM Viewer")
    app.setWindowIcon(QIcon(_resource_path("icon.svg")))

    # macOS: closing the window (red dot / Cmd+W) should not quit the app —
    # it stays running in the Dock, and reactivating reopens the window.
    # Other platforms keep the standard "quit on last window closed" behavior.
    if sys.platform == "darwin":
        app.setQuitOnLastWindowClosed(False)

    window = DicomViewerApp()
    app.set_window(window)
    window.show()

    # Headless self-test seam: when DICOMVIEWER_SELFTEST is set, replace the
    # blocking message boxes with stdout-printing shims, report the window
    # title / tree state once the event loop is running, then quit. Lets a
    # subprocess exercise the command-line argument path without a hung loop.
    if os.environ.get("DICOMVIEWER_SELFTEST"):
        _install_selftest_hooks(app, window)

    # Platforms pass option tokens of their own here (macOS' -psn_0_... among
    # them) and those must not pop a dialog. Anything not shaped like an option
    # is treated as a path, so a genuine but missing path still reports itself
    # rather than being swallowed.
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        window.load_file(sys.argv[1])

    sys.exit(app.exec())


def _install_selftest_hooks(app, window):
    from PyQt6.QtCore import QTimer

    def _shim(*args, **kwargs):
        title = args[1] if len(args) > 1 else kwargs.get("title", "")
        print(f"DIALOG={title}", flush=True)
        return QMessageBox.StandardButton.Ok

    for _name in ("warning", "critical", "information", "question"):
        setattr(QMessageBox, _name, staticmethod(_shim))

    def _report():
        root = window.tag_tree.invisibleRootItem()
        row0 = root.child(0).text(0) if root.childCount() else ""
        print(f"TITLE={window.windowTitle()}", flush=True)
        print(f"TREE_ROW0={row0}", flush=True)
        app.quit()

    QTimer.singleShot(0, _report)


if __name__ == "__main__":
    main()
