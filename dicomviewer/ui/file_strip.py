"""The file strip: a row of square previews, one for each file in the folder.

Previews are real buttons, so they take focus and name themselves to a screen
reader. Each is a picture of the file's first frame with its name under it; the
open file wears an accent ring. The pictures are made on a worker thread, nearest
the open file first, so a folder of hundreds fills in without freezing the window.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QWidget,
)

from dicomviewer.diagnostics import get_logger
from dicomviewer.render.thumbnail import thumbnail_for_path
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import plain_tooltip

log = get_logger(__name__)

#: Design system sizes: ``size-preview``, the preview's width in the
#: ``dv-preview`` class, and the strip's ``min-height``.
PREVIEW_SIZE = 68
PREVIEW_WIDTH = 84
STRIP_HEIGHT = 104
#: Room under the previews for the sideways scroll bar, so it never covers a name.
SCROLL_BAR_HEIGHT = 8
#: Radii (``radius-sm``, ``radius-md``) and the gap between a preview's picture
#: and its name.
RADIUS_SM = 3
RADIUS_MD = 4
CAPTION_GAP = 5


class ThumbnailWorker(QThread):
    """Makes the previews for a list of files, nearest the open one first."""

    #: (generation, index, picture or None when the file shows no image)
    made = Signal(int, int, object)

    def __init__(self, generation: int, paths: list[str], centre: int, size: int):
        super().__init__()
        self._generation = generation
        self._paths = paths
        self._size = size
        self._order = sorted(range(len(paths)), key=lambda i: (abs(i - centre), i))
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        for index in self._order:
            if self._cancelled:
                return
            image = thumbnail_for_path(self._paths[index], self._size)
            if self._cancelled:
                return
            self.made.emit(self._generation, index, image)


class FilePreview(QAbstractButton):
    """One square preview with its file name under it."""

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self.path = path
        self._name = os.path.basename(path)
        self._image: QImage | None = None
        self._failed = False
        self._active = False
        self.setFixedWidth(PREVIEW_WIDTH)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Read by a screen reader and shown on hover. The name is the file's,
        # so it goes through the same literal-text rule as every other label.
        self.setAccessibleName(self._name)
        self.setToolTip(plain_tooltip(self._name))

    @property
    def active(self) -> bool:
        return self._active

    @property
    def failed(self) -> bool:
        return self._failed

    @property
    def has_image(self) -> bool:
        return self._image is not None

    def set_active(self, active: bool):
        if active != self._active:
            self._active = active
            self.setAccessibleDescription("Open file" if active else "")
            self.update()

    def set_image(self, image: QImage | None):
        """Show *image*, or the warning mark for a file that has none."""
        self._image = image
        self._failed = image is None
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(PREVIEW_WIDTH, STRIP_HEIGHT)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            self.update()
        super().changeEvent(event)

    def keyPressEvent(self, event):
        # Left and Right switch files (step 5), so they go up to the window
        # rather than moving focus along the row, which a button does itself.
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            event.ignore()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = themes.color

        if self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color("hover"))
            p.drawRoundedRect(QRectF(self.rect()), RADIUS_MD, RADIUS_MD)

        picture = QRect((self.width() - PREVIEW_SIZE) // 2, 8,
                        PREVIEW_SIZE, PREVIEW_SIZE)
        if self._image is not None:
            p.save()
            path = QPainterPath()
            path.addRoundedRect(QRectF(picture), RADIUS_SM, RADIUS_SM)
            p.setClipPath(path)
            p.drawImage(picture, self._image)
            p.restore()
            p.setPen(QPen(color("border"), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(picture).adjusted(.5, .5, -.5, -.5),
                              RADIUS_SM, RADIUS_SM)
        else:
            # Not made yet, or not an image: a quiet square, with the warning
            # mark only for a file that was read and has nothing to show.
            p.setPen(QPen(color("border-strong") if self._failed else color("border"), 1))
            p.setBrush(color("field-bg"))
            p.drawRoundedRect(QRectF(picture).adjusted(.5, .5, -.5, -.5),
                              RADIUS_SM, RADIUS_SM)
            if self._failed:
                mark = icon("alert", themes.active_theme()["fg"], 22)
                mark.paint(p, QRect(picture.center().x() - 11,
                                    picture.center().y() - 11, 22, 22))

        if self._active:
            p.setBrush(Qt.BrushStyle.NoBrush)
            # The design's ring: a 2px gap of strip colour, then 2px of accent.
            p.setPen(QPen(color("chrome-bg"), 2))
            p.drawRoundedRect(QRectF(picture).adjusted(-1, -1, 1, 1),
                              RADIUS_SM + 1, RADIUS_SM + 1)
            p.setPen(QPen(color("accent"), 2))
            p.drawRoundedRect(QRectF(picture).adjusted(-3, -3, 3, 3),
                              RADIUS_SM + 3, RADIUS_SM + 3)

        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(self._active)
        p.setFont(font)
        p.setPen(color("fg-strong") if self._active else color("caption-fg"))
        caption = QFontMetrics(font).elidedText(
            self._name, Qt.TextElideMode.ElideMiddle, self.width() - 8)
        p.drawText(QRect(4, picture.bottom() + CAPTION_GAP, self.width() - 8, 16),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, caption)

        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color("accent"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1),
                              RADIUS_MD, RADIUS_MD)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.update()
        super().focusOutEvent(event)


class FileStrip(QScrollArea):
    """The row of previews, scrolling sideways."""

    #: The path of the preview the user activated.
    file_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.FILE_STRIP)
        self.setFrameShape(QFrame.Shape.NoFrame)
        # The previews take focus, not the strip: a focused scroll area spends
        # Left and Right on scrolling, and they are the keys that switch files.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(STRIP_HEIGHT + SCROLL_BAR_HEIGHT)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        body = QWidget()
        body.setObjectName(themes.FILE_STRIP_BODY)
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._row = QHBoxLayout(body)
        self._row.setContentsMargins(6, 0, 6, 0)
        self._row.setSpacing(4)
        self._row.addStretch(1)
        self.setWidget(body)

        self._previews: list[FilePreview] = []
        self._paths: list[str] = []
        self._current = -1
        self._generation = 0
        self._workers: list[ThumbnailWorker] = []

    # ── Public API ────────────────────────────────────────────────────────────

    @property
    def previews(self) -> list[FilePreview]:
        return list(self._previews)

    @property
    def current_index(self) -> int:
        return self._current

    def set_files(self, paths: list[str], current: int):
        """Show *paths*, the open file at index *current* wearing the ring.

        The same list as before only moves the ring: the previews already made
        are kept, and nothing is read again.
        """
        if paths != self._paths:
            self._rebuild(paths, current)
        self._set_current(current)

    def clear(self):
        self.set_files([], -1)

    def keyPressEvent(self, event):
        # A scroll area spends Left and Right on scrolling, even unfocused, when
        # a preview passes them up; they are the window's, to switch files.
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            event.ignore()
            return
        super().keyPressEvent(event)

    def focus_current(self):
        """Give keyboard focus to the open file's preview, if there is one."""
        if 0 <= self._current < len(self._previews):
            self._previews[self._current].setFocus(Qt.FocusReason.OtherFocusReason)

    def stop(self):
        """Stop making previews and wait for the worker: the window is closing."""
        self._generation += 1
        for worker in self._workers:
            worker.cancel()
        for worker in self._workers:
            worker.wait(5000)
        self._workers.clear()

    # ── Internals ─────────────────────────────────────────────────────────────

    def _rebuild(self, paths: list[str], current: int):
        self._generation += 1
        for worker in self._workers:
            worker.cancel()
        for preview in self._previews:
            self._row.removeWidget(preview)
            preview.deleteLater()
        self._previews = []
        self._paths = list(paths)
        self._current = -1
        for path in self._paths:
            preview = FilePreview(path)
            preview.clicked.connect(
                lambda _checked=False, p=path: self.file_requested.emit(p))
            self._row.insertWidget(self._row.count() - 1, preview)
            # Shown now rather than on the layout's next pass, so the open
            # file's preview can take focus as soon as the list is built.
            preview.show()
            self._previews.append(preview)
        if self._paths:
            self._start_worker(max(current, 0))

    def _start_worker(self, centre: int):
        worker = ThumbnailWorker(self._generation, self._paths, centre, PREVIEW_SIZE)
        worker.made.connect(self._on_made)
        worker.finished.connect(lambda w=worker: self._worker_done(w))
        # A strip destroyed without stop() (a test, an abandoned window) must
        # not leave a thread making pictures for nobody.
        self.destroyed.connect(worker.cancel)
        self._workers.append(worker)
        worker.start()

    def _worker_done(self, worker: ThumbnailWorker):
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()

    def _on_made(self, generation: int, index: int, image):
        if generation != self._generation or not 0 <= index < len(self._previews):
            return
        self._previews[index].set_image(image)

    def _set_current(self, current: int):
        if current == self._current:
            return
        self._current = current
        for i, preview in enumerate(self._previews):
            preview.set_active(i == current)
        # After the layout has placed new previews: asked at once, the open
        # file's preview is still at x = 0 and the strip would not move.
        QTimer.singleShot(0, self._reveal_current)

    def _reveal_current(self):
        if 0 <= self._current < len(self._previews):
            self.widget().layout().activate()
            self.ensureWidgetVisible(self._previews[self._current], 40, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Narrowing the window can push the open file's preview out of sight.
        QTimer.singleShot(0, self._reveal_current)
