"""The image / document display panel.

The image is fitted to the panel (SRS-028). Redesign step 14 adds the tool
rail's view changes: one mouse tool at a time drags window/level, zooms, pans
or scrolls through the frames, and the image can be rotated, flipped and
inverted, and all of it reset. They change the view only: exports still write
the frame as windowed, unrotated and uninverted (SRS-045).
"""

import math
from dataclasses import dataclass, replace

import numpy as np

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider,
    QVBoxLayout, QWidget,
)

from dicomviewer.compat import (
    DECODER_CONVERTS_YBR, convert_color_space, release_decoded_pixels,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.render.limits import (
    MAX_DECODED_BYTES, declared_pixel_bytes, incomplete_refusal, pixel_size_refusal,
)
from dicomviewer.render.pdf import PdfPages, is_encapsulated_pdf
from dicomviewer.core.window_presets import (
    FILE, FULL, FULL_RANGE_NAME, LUT, MODALITY, USER, WindowPreset, preset_list,
)
from dicomviewer.render.pixmap import (
    FramePixmaps, apply_rescale, array_to_qimage, colour_to_uint8, palette_to_rgb8,
    window_value,
)
from dicomviewer.render.probe import (
    COLOUR, GREY, PALETTE, PixelReading, ProbeInfo, read_pixel, rescale_label,
)
from dicomviewer.render.voi import file_windows, modality_source, voi_lut, voi_source
from dicomviewer.ui.plain_text import plain_label
from dicomviewer.ui.theme import VIEWPORT, VIEWPORT_TEXT

log = get_logger(__name__)

#: The mouse tools, one in force at a time: dragging on the image changes the
#: window and level, zooms, pans, or steps through the frames.
WINDOW, ZOOM, PAN, SCROLL = "window", "zoom", "pan", "scroll"
TOOLS = (WINDOW, ZOOM, PAN, SCROLL)
#: The zoom range, as a multiple of the fitted size.
MIN_ZOOM, MAX_ZOOM = 1.0, 16.0
#: A drag of this many pixels, up and down or across, steps one frame with
#: the scroll tool.
SCROLL_STEP_PX = 12
#: The wheel's angle delta for one notch, which steps one frame. A trackpad
#: sends it in small parts, which add up to steps, and a sideways swipe or a
#: tilted wheel steps the frames as a turned wheel does.
WHEEL_NOTCH = 120
#: A window/level drag across this many pixels changes the window by its own
#: width.
WINDOW_DRAG_PX = 200
_CURSORS = {
    WINDOW: Qt.CursorShape.SizeAllCursor,
    ZOOM: Qt.CursorShape.SizeVerCursor,
    PAN: Qt.CursorShape.OpenHandCursor,
    SCROLL: Qt.CursorShape.SizeVerCursor,
}


#: The preset combo's entries that are not presets.
CUSTOM_ENTRY, SAVE_ENTRY = "custom", "save"
#: The combo's last entry, which asks to keep the window as a preset.
SAVE_PRESET_TEXT = "Save current as preset…"


class DicomImagePanel(QWidget):
    """Right-side panel that renders DICOM pixel data with frame navigation
    and window/level controls."""

    #: The pixel under the pointer (a :class:`PixelReading`), or None when
    #: the pointer is not over one (SRS-077).
    probed = Signal(object)
    #: The window preset in force changed, or became Custom.
    preset_changed = Signal()
    #: The combo's Save current as preset… was chosen.
    save_preset_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._raw_frames: list[np.ndarray] = []
        # Appended to "Frame i / n" when a PDF has more pages than are offered.
        self._frames_note = ""
        self._frame_word = "Frame"
        self._pixmaps: list[QPixmap] = []
        self._current_frame = 0
        self._is_color = False
        self._wc = 128.0
        self._ww = 256.0
        #: The file's VOI LUT, which the window then applies to; None for a
        #: file with a window, or with neither.
        self._voi = None
        #: The window and level the file asked for, which Reset goes back to.
        self._default_wl = (self._wc, self._ww)
        #: What an image opens with (the settings dialog's Viewing): the
        #: file's own window, or its full range without the file's VOI; and
        #: fitted, or at actual size. The window keeps them in step.
        self.full_range_on_open = False
        self.actual_size_on_open = False
        # The view: the mouse tool, and how the frame is turned and scaled.
        self._tool = WINDOW
        self._zoom = 1.0
        #: Shown at actual size: one image pixel to one screen point, kept as
        #: the viewport resizes. The zoom is then whatever that takes.
        self._actual_size = False
        self._rotation = 0          # degrees clockwise, a multiple of 90
        self._flipped = False       # mirrored left to right
        self._inverted = False
        #: The point of the image at the viewport's centre, as fractions of
        #: its width and height: what a zoom keeps in place and a pan moves.
        self._centre = (0.5, 0.5)
        #: The size the whole image is drawn at, of which only what the
        #: viewport shows is ever drawn.
        self._drawn_size = QSize()
        self._drag: QPointF | None = None
        self._scroll_rest = 0.0     # drag not yet a whole frame, scroll tool
        self._wheel_rest = 0        # wheel turned less than a notch
        # Window presets (SRS-077): the file's, its modality, the user's.
        self._file_presets: tuple[WindowPreset, ...] = ()
        self._modality = ""
        self._user_presets: list[WindowPreset] = []
        #: Whether the built-in group for the modality (CT) is offered.
        self.built_in_presets = True
        self._full: WindowPreset | None = None
        #: The preset in force; None once the window is moved by hand.
        self._preset: WindowPreset | None = None
        #: What an image opened with, which Reset goes back to.
        self._default_preset: WindowPreset | None = None
        self._default_voi = None
        #: The presets the combo lists, which its entries index.
        self._listed: list[WindowPreset] = []
        # The pixel probe (SRS-077): how a pixel is read back, and where the
        # view drew the frame, to find the pixel under the pointer.
        self.probe_enabled = True
        self._probe_info: ProbeInfo | None = None
        self._probe_pos: QPointF | None = None
        self._shown_from: tuple[QRectF, QSize] | None = None
        self._unturn = QTransform()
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
        # The image is fitted to the viewport (SRS-028), and zoomed in is
        # panned with the pan tool, not scroll bars. A focused scroll area
        # would take Left and Right from file switching.
        self._scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # The mouse tools read the drags and the wheel on the pixel area, and
        # the probe the pointer over it, pressed or not.
        self._scroll.viewport().installEventFilter(self)
        self._scroll.viewport().setMouseTracking(True)
        self._scroll.viewport().setCursor(_CURSORS[self._tool])

        self._image_label = plain_label("Open a DICOM file\nto view its image")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Drawn on the pixel area, which is black in either theme.
        self._image_label.setObjectName(VIEWPORT_TEXT)
        # The pixel area's, so a drag that starts on the image is a tool's.
        self._image_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._scroll.setObjectName(VIEWPORT)
        self._scroll.setWidget(self._image_label)
        root.addWidget(self._scroll, stretch=1)

        # ── Frame navigation ──
        self._nav_widget = QWidget()
        nav = QHBoxLayout(self._nav_widget)
        nav.setContentsMargins(0, 0, 0, 0)

        self._prev_btn = QPushButton("◀  Prev")
        self._prev_btn.setFixedHeight(28)
        # Dragged across, it runs through the frames: an OCT volume has
        # hundreds of B-scans, too many to click through one at a time.
        self._frame_slider = QSlider(Qt.Orientation.Horizontal)
        self._frame_slider.setAccessibleName("Frame")
        self._frame_slider.setRange(0, 0)
        # Focused, it would take Left and Right from file switching.
        self._frame_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Its wheel steps the frames as the image's does, not three at a time.
        self._frame_slider.installEventFilter(self)
        self._frame_label = QLabel("Frame 1 / 1")
        self._frame_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._next_btn = QPushButton("Next  ▶")
        self._next_btn.setFixedHeight(28)

        nav.addWidget(self._prev_btn)
        nav.addWidget(self._frame_slider, stretch=1)
        nav.addWidget(self._frame_label)
        nav.addWidget(self._next_btn)

        self._prev_btn.clicked.connect(self._prev_frame)
        self._next_btn.clicked.connect(self._next_frame)
        self._frame_slider.valueChanged.connect(self._show_frame)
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

        # The presets at the left of the sliders (SRS-077).
        body = QHBoxLayout()
        body.setSpacing(8)
        self._preset_combo = QComboBox()
        self._preset_combo.setAccessibleName("Window preset")
        self._preset_combo.setFixedWidth(210)
        self._preset_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._preset_combo.activated.connect(self._on_preset_chosen)
        body.addWidget(self._preset_combo, alignment=Qt.AlignmentFlag.AlignVCenter)
        rows = QVBoxLayout()
        rows.setSpacing(2)
        body.addLayout(rows, stretch=1)
        wl.addLayout(body)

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
        rows.addLayout(wc_row)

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
        rows.addLayout(ww_row)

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

    def clear(self):
        self._raw_frames = []
        self._frames_note = ""
        self._frame_word = "Frame"
        self._pixmaps = []
        self._current_frame = 0
        self._is_color = False
        self._voi = None
        self._file_presets = ()
        self._full = None
        self._preset = self._default_preset = None
        self._probe_info = None
        self._shown_from = None
        self._reset_view()
        self._image_label.setPixmap(QPixmap())
        self._image_label.setText("No image data")
        self.probed.emit(None)
        self._nav_widget.setVisible(False)
        self._wl_widget.setVisible(False)

    def load_dataset(self, ds):
        """Decode *ds* and show it: :func:`prepare_image`, then :meth:`show_prepared`."""
        self.show_prepared(prepare_image(ds))

    def show_prepared(self, prepared: "PreparedImage"):
        """Show an image :func:`prepare_image` decoded. UI thread only.

        A preset of the user's or of the modality group stays in force if it
        is offered for the new image too (SRS-077); otherwise the image opens
        with its own first window, or its full range if the settings say so.
        """
        previous = self._preset
        self.clear()
        self._is_color = prepared.is_color
        self._frame_word = prepared.frame_word
        if prepared.message is not None:
            self._image_label.setText(prepared.message)
            return
        if prepared.is_pdf:
            # Kept as the document's own sequence: list() would draw every page.
            self._raw_frames = prepared.frames
            total = getattr(prepared.frames, "page_count", len(prepared.frames))
            self._frames_note = (f" (of {total:,} pages)"
                                 if total > len(prepared.frames) else "")
            self._pixmaps = FramePixmaps(self._raw_frames, self._wc, self._ww, True)
            self._nav_widget.setVisible(len(self._pixmaps) > 1)
            self._show_frame(0)
            return
        self._raw_frames = list(prepared.frames)
        self._probe_info = prepared.probe or (
            ProbeInfo(kind=COLOUR) if self._is_color else None)

        if not self._is_color:
            self._voi = prepared.voi
            self._wc, self._ww = prepared.wc, prepared.ww
            self._file_presets = prepared.presets
            self._modality = prepared.modality
            opened = None
            if self._raw_frames:
                self._full = WindowPreset(
                    FULL_RANGE_NAME, *_auto_window_values(self._raw_frames[0]), FULL)
                opened = self._opening_preset(prepared, previous)
            if opened is not None:
                self._preset = opened
                self._voi = opened.voi
                self._wc, self._ww = opened.wc, opened.ww
            self._default_wl = (self._wc, self._ww)
            self._default_preset, self._default_voi = self._preset, self._voi
            self._init_wl_controls()
            self._fill_preset_combo()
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
        self.preset_changed.emit()

    # ── Frames as displayed, for export ───────────────────────────────────────

    @property
    def windowable(self) -> bool:
        """Whether window/level applies: a greyscale image is shown."""
        return self.frame_count() > 0 and not self._is_color

    def frame_count(self) -> int:
        """How many frames are on offer: zero unless the panel is showing one."""
        return len(self._pixmaps)

    def current_frame(self) -> int:
        """The 0-based index of the frame on screen."""
        return self._current_frame

    def frame_image(self, index: int) -> QImage:
        """Frame *index* at full resolution, as the display renders it.

        The VOI LUT and the current window and level applied, MONOCHROME1
        inverted, colour
        expanded -- what the reader is looking at, not the stored values, and
        not scaled to the viewport. Rendered afresh from the frame array rather
        than taken from the pixmap cache, so that grayscale stays 8-bit
        grayscale instead of the screen's 32-bit format.
        """
        if not 0 <= index < self.frame_count():
            raise IndexError(index)
        return array_to_qimage(
            self._raw_frames[index], self._wc, self._ww, self._is_color, self._voi)

    # ── Window / Level ────────────────────────────────────────────────────────

    def _auto_window(self):
        if self._raw_frames:
            self._wc, self._ww = _auto_window_values(self._raw_frames[0])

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

    # ── Window presets (SRS-077) ──────────────────────────────────────────────

    def _opening_preset(self, prepared: "PreparedImage",
                        previous: WindowPreset | None) -> WindowPreset | None:
        """The preset an image opens with: *previous*, a user or modality
        preset, if it is offered for this one too; else the full range if the
        settings ask for it; else the file's own window it opened with; else,
        with none, the full range, which is what it is then shown with."""
        if (previous is not None and previous.source in (USER, MODALITY)
                and previous in self.window_presets()):
            return previous
        if self.full_range_on_open:
            return self._full               # no window, no VOI LUT
        for preset in self._file_presets:
            if prepared.voi is not None:
                if preset.voi is prepared.voi:
                    return preset
            elif preset.source == FILE and (preset.wc, preset.ww) == (prepared.wc, prepared.ww):
                return preset
        if prepared.voi is None and (prepared.wc, prepared.ww) == (self._full.wc, self._full.ww):
            return self._full               # the file gives none: its full range
        return None

    def window_presets(self) -> list[WindowPreset]:
        """What this image offers, in order: the file's windows and VOI LUTs,
        the modality's group, the user's for its modality, the full range.
        Empty unless a greyscale image is shown."""
        if self._full is None:
            return []
        return preset_list(self._file_presets, self._modality, self._user_presets,
                           self.built_in_presets, self._full)

    def preset_keys(self) -> list[tuple[str, WindowPreset]]:
        """Each preset with its key: 1 to 9 for the first nine before the
        full range, 0 for the full range, none for the rest."""
        keyed, number = [], 0
        for preset in self.window_presets():
            if preset.source == FULL:
                keyed.append(("0", preset))
            else:
                number += 1
                keyed.append((str(number) if number <= 9 else "", preset))
        return keyed

    @property
    def preset(self) -> WindowPreset | None:
        """The preset in force, or None for a window moved by hand: Custom."""
        return self._preset

    @property
    def modality(self) -> str:
        return self._modality

    def set_window_presets(self, user_presets, built_in: bool = True):
        """Offer the user's *user_presets*, and the modality group if
        *built_in*. A preset in force that is no longer offered leaves its
        window as it is, as Custom."""
        self._user_presets = list(user_presets)
        self.built_in_presets = bool(built_in)
        if self._preset is not None and self._preset not in self.window_presets():
            self._preset = None
            self.preset_changed.emit()
        if self._full is not None:
            self._fill_preset_combo()

    def apply_preset(self, preset: WindowPreset) -> bool:
        """Show the image with *preset*'s window, and its VOI LUT if it is
        one of the file's. False if no greyscale image is shown."""
        if not self.windowable or self._full is None:
            return False
        self._preset = preset
        self._voi = preset.voi
        self._wc, self._ww = float(preset.wc), float(max(preset.ww, 1))
        self._init_wl_controls()
        self._fill_preset_combo()
        try:
            self._rebuild_pixmaps()
        except Exception as e:
            log.warning("Frame could not be rendered: %s: %s", type(e).__name__, e)
            self._show_render_error(f"Cannot render image:\n{e}")
            return False
        self._update_display()
        self.preset_changed.emit()
        return True

    def apply_preset_key(self, key: str) -> bool:
        """Apply the preset that *key*, "0" to "9", stands for, if any."""
        preset = next((p for k, p in self.preset_keys() if k and k == key), None)
        return preset is not None and self.apply_preset(preset)

    @property
    def can_save_preset(self) -> bool:
        """Whether the window can be kept as a preset: not one over the
        file's VOI LUT, whose values mean nothing without it."""
        return self.windowable and self._voi is None

    def window_readout(self) -> str:
        """The window on screen and the preset's name: "W 1500  L -600 · Lung"."""
        values = WindowPreset("", self._wc, self._ww).values
        if self._voi is not None:
            values = f"VOI LUT  {values}"
        return f"{values} · {self._preset.name if self._preset else 'Custom'}"

    def _set_custom(self):
        """The window was moved by hand: no preset is in force."""
        if self._preset is None:
            return
        self._preset = None
        self._fill_preset_combo()
        self.preset_changed.emit()

    def _fill_preset_combo(self):
        combo = self._preset_combo
        combo.blockSignals(True)
        combo.clear()
        self._listed = self.window_presets()
        if self._preset is None:
            combo.addItem("Custom", CUSTOM_ENTRY)
        group = None
        for i, preset in enumerate(self._listed):
            kind = FILE if preset.source == LUT else preset.source
            if group is not None and kind != group:
                combo.insertSeparator(combo.count())
            group = kind
            combo.addItem(f"{preset.name}  ·  {preset.values}", i)
            if preset == self._preset:
                combo.setCurrentIndex(combo.count() - 1)
        combo.insertSeparator(combo.count())
        combo.addItem(SAVE_PRESET_TEXT, SAVE_ENTRY)
        if not self.can_save_preset:
            item = combo.model().item(combo.count() - 1)
            item.setEnabled(False)
            item.setToolTip("A window over the file's VOI LUT cannot be kept as a preset")
        if self._preset is None:
            combo.setCurrentIndex(0)
        readout = self.window_readout()
        combo.setToolTip(readout)
        combo.setAccessibleDescription(readout)
        combo.blockSignals(False)

    def _on_preset_chosen(self, index: int):
        data = self._preset_combo.itemData(index)
        if data == SAVE_ENTRY:
            self._fill_preset_combo()           # back to the window in force
            self.save_preset_requested.emit()
        elif isinstance(data, int) and 0 <= data < len(self._listed):
            self.apply_preset(self._listed[data])

    def _rebuild_pixmaps(self):
        self._pixmaps = FramePixmaps(
            self._raw_frames, self._wc, self._ww, self._is_color, self._voi)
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
        self._frame_label.setText(
            f"{self._frame_word} {self._current_frame + 1} / {n}{self._frames_note}")
        self._prev_btn.setEnabled(self._current_frame > 0)
        self._next_btn.setEnabled(self._current_frame < n - 1)
        self._frame_slider.blockSignals(True)
        self._frame_slider.setRange(0, n - 1)
        self._frame_slider.setPageStep(max(1, n // 10))
        self._frame_slider.setValue(self._current_frame)
        self._frame_slider.blockSignals(False)
        self._update_display()

    def _update_display(self):
        if not self._pixmaps:
            return
        try:
            pixmap = self._pixmaps[self._current_frame]
        except Exception as e:
            # A PDF page is drawn when it is reached, so one that cannot be
            # drawn is found here. Said in place, with the other pages still a
            # step away, rather than refusing the whole document.
            log.warning("Frame %d could not be rendered: %s: %s",
                        self._current_frame + 1, type(e).__name__, e)
            self._image_label.setPixmap(QPixmap())
            self._image_label.setText(
                f"Frame {self._current_frame + 1} could not be rendered:\n{e}")
            self._image_label.adjustSize()
            return
        pixmap = self._viewed(pixmap)
        shown = self._visible_part(pixmap)
        self._image_label.setText("")
        self._image_label.setPixmap(shown)
        self._image_label.resize(shown.size())
        if self._probe_pos is not None:
            self._probe(self._probe_pos)    # the pixel under it may have changed

    def _viewed(self, pixmap: QPixmap) -> QPixmap:
        """*pixmap* inverted, mirrored and turned as the view says."""
        if self._inverted:
            image = pixmap.toImage()
            image.invertPixels()
            pixmap = QPixmap.fromImage(image)
        self._unturn = QTransform()
        if self._flipped or self._rotation:
            turn = QTransform()
            turn.rotate(self._rotation)
            if self._flipped:
                turn.scale(-1, 1)
            # What transformed() applies, without the shift it takes out;
            # inverted, it takes the probe back from the view to the frame.
            self._unturn = QPixmap.trueMatrix(turn, pixmap.width(), pixmap.height()).inverted()[0]
            pixmap = pixmap.transformed(turn)
        return pixmap

    def _visible_part(self, pixmap: QPixmap) -> QPixmap:
        """What the viewport shows of *pixmap* at the zoom, drawn at that size.

        Only the part in view is scaled, never the whole image at the zoom: at
        16 times a fitted image that would be hundreds of megabytes a redraw.
        """
        view = self._scroll.viewport().size()
        if pixmap.isNull() or view.isEmpty():
            self._drawn_size = QSize()
            self._shown_from = None
            return pixmap
        fit = min(view.width() / pixmap.width(), view.height() / pixmap.height())
        if self._actual_size:
            self._zoom = 1.0 / fit
        scale = 1.0 if self._actual_size else fit * self._zoom
        drawn = QSize(max(1, round(pixmap.width() * scale)),
                      max(1, round(pixmap.height() * scale)))
        self._drawn_size = drawn
        fits = drawn.width() <= view.width() and drawn.height() <= view.height()
        whole = QRectF(0, 0, pixmap.width(), pixmap.height())
        if fits and self._actual_size:
            self._shown_from = (whole, pixmap.size())
            return pixmap                   # as it is: no resampling at 1:1
        if fits:
            scaled = pixmap.scaled(view * self._zoom, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            self._shown_from = (whole, scaled.size())
            return scaled
        size = QSize(min(drawn.width(), view.width()), min(drawn.height(), view.height()))
        self._centre = self._clamped(self._centre)
        # The viewport's rectangle on the drawn image, and so on the source.
        left = self._centre[0] * drawn.width() - size.width() / 2
        top = self._centre[1] * drawn.height() - size.height() / 2
        if self._actual_size:
            # Whole pixels, so that 1:1 copies them rather than blending two.
            left, top = round(left), round(top)
        source = QRectF(left / scale, top / scale,
                        size.width() / scale, size.height() / scale)
        self._shown_from = (source, size)
        shown = QPixmap(size)
        shown.fill(Qt.GlobalColor.black)
        painter = QPainter(shown)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(QRectF(0, 0, size.width(), size.height()), pixmap, source)
        painter.end()
        return shown

    def _clamped(self, centre: tuple[float, float]) -> tuple[float, float]:
        """*centre*, moved as little as keeps the viewport on the image."""
        view, drawn = self._scroll.viewport().size(), self._drawn_size
        if drawn.isEmpty():
            return 0.5, 0.5

        def clamp(value, shown, whole):
            if shown >= whole:
                return 0.5
            half = shown / 2 / whole
            return min(max(value, half), 1 - half)

        return (clamp(centre[0], view.width(), drawn.width()),
                clamp(centre[1], view.height(), drawn.height()))

    @property
    def centre(self) -> tuple[float, float]:
        """The point of the image at the viewport's centre, as fractions."""
        return self._centre

    # ── The tool rail's view changes ─────────────────────────────────────────

    @property
    def tool(self) -> str:
        return self._tool

    def set_tool(self, tool: str):
        """Make *tool*, one of :data:`TOOLS`, what a drag on the image does."""
        if tool not in TOOLS:
            raise ValueError(f"not a tool: {tool!r}")
        self._tool = tool
        self._scroll.viewport().setCursor(_CURSORS[tool])

    @property
    def zoom(self) -> float:
        return self._zoom

    @property
    def rotation(self) -> int:
        return self._rotation

    @property
    def flipped(self) -> bool:
        return self._flipped

    @property
    def inverted(self) -> bool:
        return self._inverted

    def window_level(self) -> tuple[float, float]:
        """The window centre and width on screen."""
        return self._wc, self._ww

    @property
    def actual_size(self) -> bool:
        """Whether the image is shown one image pixel to one screen point."""
        return self._actual_size

    def set_zoom(self, zoom: float):
        """Zoom to *zoom* times the fitted size, within MIN_ZOOM to MAX_ZOOM.

        From actual size, the range takes in the zoom that is, so that a small
        image shown below its fitted size, or a large one above 16 times it,
        zooms on from there rather than jumping into the range.
        """
        low, high = min(MIN_ZOOM, self._zoom), max(MAX_ZOOM, self._zoom)
        self._actual_size = False
        self._zoom = min(max(zoom, low), high)
        self._update_display()

    def show_actual_size(self):
        """Show the image at actual size: one image pixel to one screen point.

        Points, not device pixels: on a high-density screen each image pixel
        is drawn on the screen's two or three pixels a point, as every other
        size the viewer shows is.
        """
        self._actual_size = True
        self._update_display()

    def fit_to_window(self):
        """Fit the whole image in the viewport, the zoom of a file as opened."""
        self._actual_size = False
        self._zoom = 1.0
        self._centre = (0.5, 0.5)
        self._update_display()

    def rotate(self):
        """Turn the image a quarter turn clockwise."""
        self._rotation = (self._rotation + 90) % 360
        self._update_display()

    def flip(self):
        """Mirror the image left to right."""
        self._flipped = not self._flipped
        self._update_display()

    def invert(self):
        """Show the image's greys the other way round, or back again."""
        self._inverted = not self._inverted
        self._update_display()

    def reset_view(self):
        """Back to the file as opened: fitted, upright, its own window/level,
        and the preset it opened with."""
        self._reset_view()
        if self._raw_frames and not self._is_color and self._wl_widget.isVisible():
            self._wc, self._ww = self._default_wl
            self._voi = self._default_voi
            self._preset = self._default_preset
            self._init_wl_controls()
            self._fill_preset_combo()
            self._rebuild_pixmaps()
            self.preset_changed.emit()
        self._update_display()

    def _reset_view(self):
        self._zoom = 1.0
        self._actual_size = self.actual_size_on_open
        self._centre = (0.5, 0.5)
        self._rotation = 0
        self._flipped = False
        self._inverted = False

    def _set_window_level(self, wc: float, ww: float):
        """Move the sliders, which redraw the image, to *wc* and *ww*."""
        self._wc_slider.setValue(round(wc))
        self._ww_slider.setValue(max(1, round(ww)))

    def eventFilter(self, watched, event):
        if watched is not self._scroll.viewport():
            if watched is self._frame_slider and event.type() == QEvent.Type.Wheel:
                self._wheel_frames(event)
                return True
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseMove:
            self._probe_pos = event.position()
            self._probe(self._probe_pos)
        elif kind == QEvent.Type.Leave:
            self._probe_pos = None
            self.probed.emit(None)
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.position()
            self._scroll_rest = 0.0
            self._wheel_rest = 0
            if self._tool == PAN:
                watched.setCursor(Qt.CursorShape.ClosedHandCursor)
            return False                # the window still sees the click
        if kind == QEvent.Type.MouseMove and self._drag is not None:
            delta = event.position() - self._drag
            self._drag = event.position()
            self._drag_by(delta.x(), delta.y())
            return True
        if kind == QEvent.Type.MouseButtonRelease and self._drag is not None:
            self._drag = None
            watched.setCursor(_CURSORS[self._tool])
            return True
        if kind == QEvent.Type.Wheel:
            angle = event.angleDelta()
            if self._tool == ZOOM and abs(angle.y()) >= abs(angle.x()):
                # Zoom follows the wheel smoothly, part notches and all.
                self.set_zoom(self._zoom * 1.25 ** (angle.y() / WHEEL_NOTCH))
                return True
            self._wheel_frames(event)
            return True
        return False

    def _wheel_frames(self, event):
        """Step through the frames as *event* turns the wheel, a frame a whole
        notch: away from the user, or sideways to the left, goes back."""
        angle = event.angleDelta()
        # Whichever way it mostly goes: a trackpad swipe is never quite level.
        delta = angle.y() if abs(angle.y()) >= abs(angle.x()) else angle.x()
        self._wheel_rest += delta
        notches = int(self._wheel_rest / WHEEL_NOTCH)   # towards zero
        if notches:
            self._wheel_rest -= notches * WHEEL_NOTCH
            self._show_frame(self._current_frame - notches)

    def _drag_by(self, dx: float, dy: float):
        if not self._pixmaps:
            return
        if self._tool == WINDOW:
            if self._wl_widget.isVisible():
                # Right widens the window, down raises the level.
                step = max(self._ww, 1.0) / WINDOW_DRAG_PX
                self._set_window_level(self._wc + dy * step, self._ww + dx * step)
        elif self._tool == ZOOM:
            self.set_zoom(self._zoom * 1.01 ** -dy)     # up zooms in
        elif self._tool == PAN:
            drawn = self._drawn_size
            if not drawn.isEmpty():
                # The image follows the hand.
                self._centre = self._clamped((self._centre[0] - dx / drawn.width(),
                                              self._centre[1] - dy / drawn.height()))
                self._update_display()
        elif self._tool == SCROLL:
            # Down or to the right goes onwards, whichever the drag mostly is.
            self._scroll_rest += dy if abs(dy) >= abs(dx) else dx
            while abs(self._scroll_rest) >= SCROLL_STEP_PX:
                step = 1 if self._scroll_rest > 0 else -1
                self._scroll_rest -= step * SCROLL_STEP_PX
                self._show_frame(self._current_frame + step)

    def _prev_frame(self):
        self._show_frame(self._current_frame - 1)

    def _next_frame(self):
        self._show_frame(self._current_frame + 1)

    def _on_wc_changed(self, value: int):
        self._wc = float(value)
        self._wc_val_label.setText(str(value))
        self._set_custom()
        self._rebuild_pixmaps()
        self._update_display()

    def _on_ww_changed(self, value: int):
        self._ww = float(max(1, value))
        self._ww_val_label.setText(str(value))
        self._set_custom()
        self._rebuild_pixmaps()
        self._update_display()

    # ── The pixel probe (SRS-077) ─────────────────────────────────────────────

    def pixel_at(self, pos: QPointF) -> tuple[int, int] | None:
        """The frame's column and row under *pos*, a point on the pixel area,
        whatever the zoom, pan, rotation and flip; None off the image."""
        if self._shown_from is None or not self._pixmaps:
            return None
        source, shown = self._shown_from
        if shown.isEmpty():
            return None
        here = pos - QPointF(self._image_label.pos())
        if not (0 <= here.x() < shown.width() and 0 <= here.y() < shown.height()):
            return None
        viewed = QPointF(source.left() + here.x() * source.width() / shown.width(),
                         source.top() + here.y() * source.height() / shown.height())
        point = self._unturn.map(viewed)
        frame = self._raw_frames[self._current_frame]
        x, y = math.floor(point.x()), math.floor(point.y())
        if 0 <= x < frame.shape[1] and 0 <= y < frame.shape[0]:
            return x, y
        return None

    def reading_at(self, pos: QPointF) -> PixelReading | None:
        """What the probe says of the pixel under *pos*, or None."""
        if self._probe_info is None or not self._raw_frames:
            return None
        at = self.pixel_at(pos)
        if at is None:
            return None
        try:
            return read_pixel(self._probe_info, self._raw_frames, self._current_frame,
                              *at, self._wc, self._ww, self._voi, self._inverted)
        except Exception as e:              # noqa: BLE001 - never costs the view
            log.debug("Pixel not read: %s: %s", type(e).__name__, e)
            return None

    def _probe(self, pos: QPointF):
        if self.probe_enabled:
            self.probed.emit(self.reading_at(pos))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_display()


# ── Decoding, kept free of widgets ───────────────────────────────────────────
#
# Everything slow about showing a file -- decoding the pixel data, the Modality
# LUT, colour conversion, rasterising PDF pages -- happens here, with no widget
# touched, so the window can run it on a worker thread and stay responsive.


@dataclass(frozen=True)
class PreparedImage:
    """What :func:`prepare_image` decoded, ready for :meth:`show_prepared`."""

    frames: tuple = ()
    is_color: bool = False
    wc: float = 128.0
    ww: float = 256.0
    #: The VOI LUT the window applies to (:class:`dicomviewer.render.voi.VoiLut`),
    #: when the file has one and no window.
    voi: object = None
    #: Shown in place of an image when it cannot be shown; frames is then empty.
    message: str | None = None
    is_pdf: bool = False
    #: What the footer calls a frame: "Page" for a PDF opened as a file.
    frame_word: str = "Frame"
    #: The file's own windows and VOI LUTs as window presets (SRS-077), in
    #: the units the frames are in: the first is the one it opens with.
    presets: tuple = ()
    #: The file's Modality (0008,0060), upper case; empty when it has none.
    modality: str = ""
    #: How to read a pixel back for the probe (SRS-077); None for a PDF.
    probe: ProbeInfo | None = None


def _auto_window_values(frame) -> tuple[float, float]:
    lo, hi = float(frame.min()), float(frame.max())   # no cast: only min/max is read
    if not (math.isfinite(lo) and math.isfinite(hi)):
        # Float pixel data can hold NaN or inf, which cannot place the
        # sliders; window over the finite values, or a unit range.
        finite = frame[np.isfinite(frame)]
        lo, hi = ((float(finite.min()), float(finite.max()))
                  if finite.size else (0.0, 1.0))
    return (lo + hi) / 2.0, max(hi - lo, 1.0)


def prepare_image(ds) -> PreparedImage:
    """Decode *ds* into display frames. Touches no widget: safe off the UI thread."""
    # ── Encapsulated PDF takes priority ──
    if is_encapsulated_pdf(ds):
        return _prepare_pdf(ds)

    # ── Decode pixel data ──
    # Checked from the header first: pydicom allocates whatever size the
    # header declares, so a crafted file could otherwise exhaust memory.
    refusal = pixel_size_refusal(ds)
    if refusal:
        log.warning("Pixel data not decoded: declared size %d bytes is over "
                    "the %d-byte limit", declared_pixel_bytes(ds),
                    MAX_DECODED_BYTES)
        return PreparedImage(message=refusal)
    # A file cut short is never drawn as if it were the whole image.
    refusal = incomplete_refusal(ds)
    if refusal:
        log.warning("Pixel data not decoded: shorter than its header describes")
        return PreparedImage(message=refusal)
    try:
        arr = ds.pixel_array
    except Exception as e:
        log.warning("Pixel data could not be decoded: %s: %s",
                    type(e).__name__, e)
        return PreparedImage(message=f"Cannot render image:\n{e}")
    decoded = arr       # pydicom keeps this one cached on the dataset

    photometric = getattr(ds, "PhotometricInterpretation", "MONOCHROME2")
    if isinstance(photometric, bytes):
        photometric = photometric.decode()
    photometric = photometric.strip()

    is_color = photometric not in ("MONOCHROME1", "MONOCHROME2")
    modality = str(getattr(ds, "Modality", "") or "").strip().upper()
    probe = ProbeInfo(kind=PALETTE if photometric == "PALETTE COLOR"
                      else COLOUR if is_color else GREY,
                      integer=decoded.dtype.kind in "iu")

    # Modality LUT (Rescale Slope/Intercept) first, per the DICOM pipeline, so
    # every later step -- inversion, windowing, the sliders -- works in the
    # rescaled output units (Hounsfield for CT) the stored window refers to.
    # An enhanced multi-frame image keeps its rescale in a functional group.
    if not is_color:
        try:
            source = modality_source(ds)
            arr = apply_rescale(arr, source)
        except Exception as e:
            # Not a failure the user sees: the image renders in stored
            # values instead. Logged because a wrong window on a CT is
            # traced back to exactly this line.
            log.debug("No modality LUT applied: %s: %s",
                      type(e).__name__, e)
        else:
            probe = _rescale_probe(probe, source, modality, decoded)

    # PALETTE COLOR stores palette indices, not intensities. Expand them
    # through the LUT here or the renderer would paint the raw indices as grey.
    if photometric == "PALETTE COLOR":
        try:
            arr = palette_to_rgb8(arr, ds)
        except Exception as e:
            log.warning("PALETTE COLOR LUT could not be applied: %s: %s",
                        type(e).__name__, e)
            return PreparedImage(is_color=is_color,
                                 message=f"Cannot render image:\n{e}")

    # Convert YBR colour space → RGB
    if photometric in ("YBR_FULL", "YBR_FULL_422") and not DECODER_CONVERTS_YBR:
        try:
            arr = convert_color_space(arr, photometric, "RGB")
        except Exception as e:
            # Never fall through silently: un-converted YBR renders as
            # confident false colour, which is worse than no image at all.
            log.warning("%s could not be converted to RGB: %s: %s",
                        photometric, type(e).__name__, e)
            return PreparedImage(is_color=is_color,
                                 message=f"Cannot render image:\n{e}")

    # Colour samples wider than 8 bits are scaled, not cut to their low byte.
    if is_color and photometric != "PALETTE COLOR":
        arr = colour_to_uint8(arr, ds)

    # The VOI: a window, or a VOI LUT that the window then applies to. Read
    # before MONOCHROME1's inversion, as the LUT maps the values as they are.
    # Every window and LUT the file offers is a preset; the LUT it opens
    # with is the first preset's.
    voi = lut = None
    offered = []
    if not is_color:
        voi = voi_source(ds)
        for window in file_windows(ds):
            made = None
            if window.lut_item is not None:
                made = voi_lut(window.lut_item, ds, arr)
                if made is None:
                    continue
                if window.lut_item is voi.lut_item:
                    lut = made
            offered.append((window, made))
        if voi.wc is None and voi.lut_item is not None and lut is None:
            lut = voi_lut(voi.lut_item, ds, arr)

    # Invert MONOCHROME1 so bright = high value. Remember the pivot: the
    # dataset's window is expressed against the stored (un-inverted) values,
    # so it has to be reflected through the same pivot to stay meaningful,
    # and a VOI LUT looks its values up through it and is inverted after.
    mono1_pivot = None
    if photometric == "MONOCHROME1":
        top = arr.max()
        mono1_pivot = float(top)
        if arr is decoded or not arr.flags.writeable:
            arr = top - arr                     # never alter pydicom's copy
        else:
            np.subtract(top, arr, out=arr)      # our own copy: no second one

    # ── Split into frames ──
    n_frames = getattr(ds, "NumberOfFrames", 1)
    try:
        n_frames = int(n_frames)
    except (TypeError, ValueError):
        n_frames = 1

    if n_frames > 1 and (arr.ndim == 4                          # (F, H, W, 3) colour
                         or (arr.ndim == 3 and not is_color)):  # (F, H, W) grayscale
        frames = tuple(arr[i] for i in range(arr.shape[0]))
    else:
        frames = (arr,)
    if probe.stored_frames is not None or probe.kind == PALETTE:
        # The stored values cannot be worked back from these frames: the
        # probe reads them from the decode, frame by frame as the frames.
        stored = decoded if probe.kind == PALETTE else probe.stored_frames
        stored = (tuple(stored[i] for i in range(stored.shape[0]))
                  if len(frames) > 1 and stored.ndim >= 3 else (stored,))
        probe = replace(probe, stored_frames=stored)
    probe = replace(probe, mono1_pivot=mono1_pivot)

    # Once the frames are a copy of their own, pydicom's cached decode is a
    # second full image held for nothing.
    if not np.may_share_memory(arr, decoded):
        release_decoded_pixels(ds)

    if is_color:
        return PreparedImage(frames=frames, is_color=True, modality=modality, probe=probe)

    # ── Window / Level defaults ──
    if voi.wc is not None:
        wc, ww = voi.wc, voi.ww
        if mono1_pivot is not None:
            wc = mono1_pivot - wc
    elif lut is not None:
        if mono1_pivot is not None:
            lut = lut.mirrored(mono1_pivot)
            # The preset of the LUT it opens with is that LUT, mirrored.
            offered = [(w, lut if m is not None and w.lut_item is voi.lut_item else m)
                       for w, m in offered]
        # The LUT's whole output, black to white, which is what it asks for.
        wc, ww = lut.window
    else:
        wc, ww = _auto_window_values(frames[0])
    return PreparedImage(frames=frames, wc=wc, ww=ww, voi=lut, modality=modality,
                         presets=_file_presets(offered, mono1_pivot, lut), probe=probe)


def _rescale_probe(probe: ProbeInfo, source, modality: str, decoded) -> ProbeInfo:
    """*probe* with the Modality LUT that apply_rescale applied from *source*."""
    if "ModalityLUTSequence" in source:
        lut_type = str(getattr(source.ModalityLUTSequence[0], "ModalityLUTType", "")
                       or "").strip() if source.ModalityLUTSequence else ""
        return replace(probe, rescaled=True, stored_frames=decoded,
                       rescale_label=rescale_label(modality, lut_type))
    try:
        slope = window_value(source.RescaleSlope)
        intercept = window_value(source.RescaleIntercept)
    except AttributeError:
        return probe                # no rescale: the frames hold the stored values
    if slope is None or intercept is None or slope == 0:
        return probe
    rescale_type = str(getattr(source, "RescaleType", "") or "").strip()
    return replace(probe, slope=slope, intercept=intercept,
                   rescaled=slope != 1 or intercept != 0,
                   rescale_label=rescale_label(modality, rescale_type))


def _file_presets(offered, mono1_pivot, opened_lut) -> tuple[WindowPreset, ...]:
    """The file's windows and VOI LUTs as presets in display units: a window
    reflected through MONOCHROME1's pivot as the frames are, a LUT mirrored
    through it; each named by the file, else "Window 1", "VOI LUT 1"…"""
    presets, windows, luts = [], 0, 0
    for index, (window, made) in enumerate(offered):
        if made is None:
            windows += 1
            wc = window.wc if mono1_pivot is None else mono1_pivot - window.wc
            presets.append(WindowPreset(window.name or f"Window {windows}", wc,
                                        window.ww, FILE, index=index))
            continue
        luts += 1
        if made is not opened_lut and mono1_pivot is not None:
            made = made.mirrored(mono1_pivot)
        wc, ww = made.window
        presets.append(WindowPreset(window.name or f"VOI LUT {luts}", wc, ww, LUT,
                                    index=index, voi=made))
    return tuple(presets)


def _prepare_pdf(ds) -> PreparedImage:
    """Rasterise every page of an encapsulated PDF as a frame."""
    try:
        pdf_bytes = bytes(ds.EncapsulatedDocument)
    except Exception as e:
        log.warning("Encapsulated document could not be read: %s: %s",
                    type(e).__name__, e)
        return PreparedImage(message=f"Cannot extract PDF data:\n{e}")

    try:
        pages = PdfPages(pdf_bytes)
    except Exception as e:
        log.warning("Encapsulated PDF could not be opened: %s: %s",
                    type(e).__name__, e)
        return PreparedImage(message=f"Cannot open PDF:\n{e}")

    if not len(pages):
        return PreparedImage(is_color=True,
                             message="PDF contains no renderable pages.")
    if pages.page_count > len(pages):
        log.warning("Encapsulated PDF has %d pages; offering the first %d",
                    pages.page_count, len(pages))
    # Pages are drawn when shown, so a long report opens as fast as a short
    # one; a page that cannot be drawn says so when it is reached.
    return PreparedImage(frames=pages, is_color=True, is_pdf=True)
