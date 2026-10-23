"""The image / document display panel.

The image is fitted to the panel (SRS-028). Redesign step 14 adds the tool
rail's view changes: one mouse tool at a time drags window/level, zooms, pans
or scrolls through the frames, and the image can be rotated, flipped and
inverted, and all of it reset. They change the view only: exports still write
the frame as windowed, unrotated and uninverted (SRS-045).
"""

import math
from dataclasses import dataclass

import numpy as np

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider,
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
from dicomviewer.render.pixmap import (
    FramePixmaps, apply_rescale, array_to_qimage, colour_to_uint8, palette_to_rgb8,
)
from dicomviewer.render.voi import modality_source, voi_lut, voi_source
from dicomviewer.ui.plain_text import plain_label
from dicomviewer.ui.theme import VIEWPORT, VIEWPORT_TEXT

log = get_logger(__name__)

#: The mouse tools, one in force at a time: dragging on the image changes the
#: window and level, zooms, pans, or steps through the frames.
WINDOW, ZOOM, PAN, SCROLL = "window", "zoom", "pan", "scroll"
TOOLS = (WINDOW, ZOOM, PAN, SCROLL)
#: The zoom range, as a multiple of the fitted size.
MIN_ZOOM, MAX_ZOOM = 1.0, 16.0
#: A drag of this many pixels steps one frame with the scroll tool.
SCROLL_STEP_PX = 12
#: The wheel's angle delta for one notch, which steps one frame. A trackpad
#: sends it in small parts, which add up to steps.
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


class DicomImagePanel(QWidget):
    """Right-side panel that renders DICOM pixel data with frame navigation
    and window/level controls."""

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
        # The mouse tools read the drags and the wheel on the pixel area.
        self._scroll.viewport().installEventFilter(self)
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

    def clear(self):
        self._raw_frames = []
        self._frames_note = ""
        self._frame_word = "Frame"
        self._pixmaps = []
        self._current_frame = 0
        self._is_color = False
        self._voi = None
        self._reset_view()
        self._image_label.setPixmap(QPixmap())
        self._image_label.setText("No image data")
        self._nav_widget.setVisible(False)
        self._wl_widget.setVisible(False)

    def load_dataset(self, ds):
        """Decode *ds* and show it: :func:`prepare_image`, then :meth:`show_prepared`."""
        self.show_prepared(prepare_image(ds))

    def show_prepared(self, prepared: "PreparedImage"):
        """Show an image :func:`prepare_image` decoded. UI thread only."""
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

        if not self._is_color:
            self._voi = prepared.voi
            self._wc, self._ww = prepared.wc, prepared.ww
            if self.full_range_on_open and self._raw_frames:
                # Every value from black to white: no window, no VOI LUT.
                self._voi = None
                self._wc, self._ww = _auto_window_values(self._raw_frames[0])
            self._default_wl = (self._wc, self._ww)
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

    def _viewed(self, pixmap: QPixmap) -> QPixmap:
        """*pixmap* inverted, mirrored and turned as the view says."""
        if self._inverted:
            image = pixmap.toImage()
            image.invertPixels()
            pixmap = QPixmap.fromImage(image)
        if self._flipped or self._rotation:
            turn = QTransform()
            turn.rotate(self._rotation)
            if self._flipped:
                turn.scale(-1, 1)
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
            return pixmap
        fit = min(view.width() / pixmap.width(), view.height() / pixmap.height())
        if self._actual_size:
            self._zoom = 1.0 / fit
        scale = 1.0 if self._actual_size else fit * self._zoom
        drawn = QSize(max(1, round(pixmap.width() * scale)),
                      max(1, round(pixmap.height() * scale)))
        self._drawn_size = drawn
        fits = drawn.width() <= view.width() and drawn.height() <= view.height()
        if fits and self._actual_size:
            return pixmap                   # as it is: no resampling at 1:1
        if fits:
            return pixmap.scaled(view * self._zoom, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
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
        """Back to the file as opened: fitted, upright, its own window/level."""
        self._reset_view()
        if self._raw_frames and not self._is_color and self._wl_widget.isVisible():
            self._wc, self._ww = self._default_wl
            self._init_wl_controls()
            self._rebuild_pixmaps()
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
            return False
        kind = event.type()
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
            delta = event.angleDelta().y()
            if self._tool == ZOOM:
                # Zoom follows the wheel smoothly, part notches and all.
                self.set_zoom(self._zoom * 1.25 ** (delta / WHEEL_NOTCH))
                return True
            # The wheel steps through the frames with every other tool, a
            # frame a whole notch; away from the user goes back.
            self._wheel_rest += delta
            notches = int(self._wheel_rest / WHEEL_NOTCH)   # towards zero
            if notches:
                self._wheel_rest -= notches * WHEEL_NOTCH
                self._show_frame(self._current_frame - notches)
            return True
        return False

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
            self._scroll_rest += dy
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

    # Modality LUT (Rescale Slope/Intercept) first, per the DICOM pipeline, so
    # every later step -- inversion, windowing, the sliders -- works in the
    # rescaled output units (Hounsfield for CT) the stored window refers to.
    # An enhanced multi-frame image keeps its rescale in a functional group.
    if not is_color:
        try:
            arr = apply_rescale(arr, modality_source(ds))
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
    voi = lut = None
    if not is_color:
        voi = voi_source(ds)
        if voi.wc is None and voi.lut_item is not None:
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

    # Once the frames are a copy of their own, pydicom's cached decode is a
    # second full image held for nothing.
    if not np.may_share_memory(arr, decoded):
        release_decoded_pixels(ds)

    if is_color:
        return PreparedImage(frames=frames, is_color=True)

    # ── Window / Level defaults ──
    if voi.wc is not None:
        wc, ww = voi.wc, voi.ww
        if mono1_pivot is not None:
            wc = mono1_pivot - wc
    elif lut is not None:
        if mono1_pivot is not None:
            lut = lut.mirrored(mono1_pivot)
        # The LUT's whole output, black to white, which is what it asks for.
        wc, ww = lut.window
    else:
        wc, ww = _auto_window_values(frames[0])
    return PreparedImage(frames=frames, wc=wc, ww=ww, voi=lut)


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
