"""The image / document display panel."""

import numpy as np

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QSlider, QVBoxLayout, QWidget,
)

from dicomviewer.compat import (
    _DECODER_CONVERTS_YBR, apply_modality_lut, convert_color_space,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.render.pdf import _is_encapsulated_pdf, render_pdf_frames
from dicomviewer.render.pixmap import (
    _FramePixmaps, _palette_to_rgb8, _window_value, array_to_qimage,
)

log = get_logger(__name__)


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
        if _is_encapsulated_pdf(ds):
            self._load_pdf(ds)
            return

        # ── Decode pixel data ──
        try:
            arr = ds.pixel_array
        except Exception as e:
            log.warning("Pixel data could not be decoded: %s: %s",
                        type(e).__name__, e)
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
            except Exception as e:
                # Not a failure the user sees: the image renders in stored
                # values instead. Logged because a wrong window on a CT is
                # traced back to exactly this line.
                log.debug("No modality LUT applied: %s: %s",
                          type(e).__name__, e)

        # PALETTE COLOR stores palette indices, not intensities. Expand them
        # through the LUT here or the renderer would paint the raw indices as grey.
        if photometric == "PALETTE COLOR":
            try:
                arr = _palette_to_rgb8(arr, ds)
            except Exception as e:
                log.warning("PALETTE COLOR LUT could not be applied: %s: %s",
                            type(e).__name__, e)
                self._image_label.setText(f"Cannot render image:\n{e}")
                return

        # Convert YBR colour space → RGB
        if photometric in ("YBR_FULL", "YBR_FULL_422") and not _DECODER_CONVERTS_YBR:
            try:
                arr = convert_color_space(arr, photometric, "RGB")
            except Exception as e:
                # Never fall through silently: un-converted YBR renders as
                # confident false colour, which is worse than no image at all.
                log.warning("%s could not be converted to RGB: %s: %s",
                            photometric, type(e).__name__, e)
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
            log.warning("Frame could not be rendered: %s: %s",
                        type(e).__name__, e)
            self._show_render_error(f"Cannot render image:\n{e}")
            return
        self._nav_widget.setVisible(len(self._pixmaps) > 1)
        self._show_frame(0)

    # ── Frames as displayed, for export ───────────────────────────────────────

    def frame_count(self) -> int:
        """How many frames are on offer: zero unless the panel is showing one."""
        return len(self._pixmaps)

    def current_frame(self) -> int:
        """The 0-based index of the frame on screen."""
        return self._current_frame

    def frame_image(self, index: int) -> QImage:
        """Frame *index* at full resolution, as the display renders it.

        The current window and level applied, MONOCHROME1 inverted, colour
        expanded -- what the reader is looking at, not the stored values, and
        not scaled to the viewport. Rendered afresh from the frame array rather
        than taken from the pixmap cache, so that grayscale stays 8-bit
        grayscale instead of the screen's 32-bit format.
        """
        if not 0 <= index < self.frame_count():
            raise IndexError(index)
        return array_to_qimage(
            self._raw_frames[index], self._wc, self._ww, self._is_color)

    # ── Internal helpers ──────────────────────────────────────────────────────

    # ── PDF support ───────────────────────────────────────────────────────────

    def _load_pdf(self, ds):
        """Render every page of an encapsulated PDF as a frame."""
        try:
            pdf_bytes = bytes(ds.EncapsulatedDocument)
        except Exception as e:
            log.warning("Encapsulated document could not be read: %s: %s",
                        type(e).__name__, e)
            self._image_label.setText(f"Cannot extract PDF data:\n{e}")
            return

        try:
            frames, failed = render_pdf_frames(pdf_bytes)
        except Exception as e:
            log.warning("Encapsulated PDF could not be opened: %s: %s",
                        type(e).__name__, e)
            self._image_label.setText(f"Cannot open PDF:\n{e}")
            return

        self._is_color = True
        self._raw_frames.extend(frames)

        if failed:
            # Frame numbers would no longer line up with page numbers, so show what
            # went wrong rather than a silently incomplete document.
            pages = ", ".join(str(n) for n in failed)
            log.warning("PDF page(s) %s could not be rendered; "
                        "showing none, because the frame numbers would no "
                        "longer be the page numbers", pages)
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
