"""The file strip: a row of square previews, one for each file in the folder.

Previews are real buttons, so they take focus and name themselves to a screen
reader. Each is a picture of the file's first frame with its name under it; the
open file wears an accent ring. The pictures are made on a worker thread, nearest
the open file first, so a folder of hundreds fills in without freezing the window.
With two files side by side (step 12), each preview of a file on screen carries
the letter of the slot showing it, A or B, both for a file in both.

Only the squares in view, and a few either side, have a picture (step 6). A
picture made once is kept in a cache, so scrolling back, or coming back to the
folder, shows it at once rather than reading the file again. A counter at the
strip's right end gives the open file's place in the folder, n / N.
"""

from __future__ import annotations

import os
from collections import OrderedDict

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from dicomviewer.diagnostics import get_logger
from dicomviewer.render.thumbnail import thumbnail_for_path
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import ElidedLabel, plain_label, plain_tooltip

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
#: The row's side margins and the gap between previews.
ROW_MARGIN = 6
ROW_SPACING = 4
#: Previews either side of the visible ones that also get a picture, so a short
#: scroll finds them ready.
LOOKAHEAD = 6
#: Pictures kept for the session. Each is about 74 KB, so this is about 30 MB.
CACHE_SIZE = 400
#: Wait after the last scroll step before asking for pictures, so dragging the
#: scroll bar across a long folder does not start a read for every position.
SCROLL_SETTLE_MS = 40
#: The width set aside at the strip's right end for the n / N counter.
COUNTER_WIDTH = 72
#: The width of the scope chip at the strip's left end (D6).
SCOPE_WIDTH = 148
#: A slot letter's badge (``dv-badge``: min-width 18px, height 16px).
BADGE_WIDTH = 18
BADGE_HEIGHT = 16


class ThumbnailCache:
    """The pictures made so far, by path; the least recently used go first.

    ``None`` is kept too: a file found to have no picture is not read again.
    """

    MISSING = object()

    def __init__(self, capacity: int = CACHE_SIZE):
        self.capacity = capacity
        self._items: OrderedDict[str, QImage | None] = OrderedDict()

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, path: str) -> bool:
        return path in self._items

    def get(self, path: str):
        """The picture for *path*, ``None`` for no picture, or :attr:`MISSING`."""
        if path not in self._items:
            return self.MISSING
        self._items.move_to_end(path)
        return self._items[path]

    def put(self, path: str, image: QImage | None):
        self._items[path] = image
        self._items.move_to_end(path)
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)


class ThumbnailWorker(QThread):
    """Makes the previews for a list of files, nearest the open one first.

    *indices* limits the work to those files; by default it is all of them.
    """

    #: (generation, index, picture or None when the file shows no image)
    made = Signal(int, int, object)

    def __init__(self, generation: int, paths: list[str], centre: int, size: int,
                 indices=None):
        super().__init__()
        self._generation = generation
        self._paths = paths
        self._size = size
        wanted = range(len(paths)) if indices is None else indices
        self._order = sorted(wanted, key=lambda i: (abs(i - centre), i))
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
    """One square preview with its file name, or *caption*, under it."""

    def __init__(self, path: str, parent=None, caption: str | None = None):
        super().__init__(parent)
        self.path = path
        self._name = caption or os.path.basename(path)
        self._image: QImage | None = None
        self._failed = False
        self._active = False
        self._letters: tuple[str, ...] = ()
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

    @property
    def made(self) -> bool:
        """Whether the preview shows its picture or its warning mark."""
        return self._image is not None or self._failed

    @property
    def letters(self) -> tuple[str, ...]:
        """The letters of the slots showing this file, in slot order."""
        return self._letters

    def set_active(self, active: bool):
        if active != self._active:
            self._active = active
            self._describe()
            self.update()

    def set_letters(self, letters):
        """Badge the preview with the letters of the slots showing its file."""
        letters = tuple(letters)
        if letters != self._letters:
            self._letters = letters
            self._describe()
            self.update()

    def _describe(self):
        parts = ["Open file"] if self._active else []
        if self._letters:
            parts.append("In slot " + " and ".join(self._letters))
        self.setAccessibleDescription(", ".join(parts))

    def set_image(self, image: QImage | None):
        """Show *image*, or the warning mark for a file that has none."""
        self._image = image
        self._failed = image is None
        self.update()

    def clear_image(self):
        """Back to the quiet square: scrolled far out of view."""
        if self.made:
            self._image = None
            self._failed = False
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

        # The slot letters, as the slot headers carry them: badges along the
        # picture's top left corner (``dv-badge``, 3px in).
        if self._letters:
            font = QFont(self.font())
            font.setPixelSize(10)
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            x = picture.left() + 3
            for letter in self._letters:
                badge = QRect(x, picture.top() + 3, BADGE_WIDTH, BADGE_HEIGHT)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color("btn-bg"))
                p.drawRoundedRect(QRectF(badge), RADIUS_SM, RADIUS_SM)
                p.setPen(color("btn-fg"))
                p.drawText(badge, Qt.AlignmentFlag.AlignCenter, letter)
                x += BADGE_WIDTH + 2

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


class ScopeChip(QFrame):
    """What the strip is narrowed to, a series or a study, at its left end,
    with a × that shows the whole folder again (D6)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.FILE_STRIP_SCOPE)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 4, 0)
        layout.setSpacing(2)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addStretch(1)
        self.title = ElidedLabel()
        self.title.setObjectName(themes.FILE_STRIP_SCOPE_TITLE)
        text.addWidget(self.title)
        self.detail = plain_label()
        self.detail.setObjectName(themes.MUTED_TEXT)
        font = QFont(self.detail.font())
        font.setPixelSize(11)
        self.detail.setFont(font)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        text.addWidget(self.detail)
        text.addStretch(1)
        layout.addLayout(text, stretch=1)
        self.close_button = QToolButton()
        self.close_button.setAutoRaise(True)
        self.close_button.setFixedSize(20, 20)
        self.close_button.setToolTip("Show the whole folder")
        self.close_button.setAccessibleName("Show the whole folder")
        layout.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignTop)
        self.paint_icons()

    def set_text(self, title: str, detail: str):
        self.title.setText(title)
        self.detail.setText(detail)
        self.setAccessibleName(f"Showing {title}, {detail}")

    def paint_icons(self):
        self.close_button.setIcon(icon("close", themes.active_theme()["fg-muted"]))

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            self.paint_icons()
        super().changeEvent(event)


class FileStrip(QScrollArea):
    """The row of previews, scrolling sideways."""

    #: The path of the preview the user activated.
    file_requested = Signal(str)
    #: The scope chip's ×: show the whole folder again.
    scope_closed = Signal()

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

        body, self._row = self._new_row()
        self.setWidget(body)

        self._previews: list[FilePreview] = []
        self._paths: list[str] = []
        self._captions: list[str] | None = None
        #: The slot letters each path's preview carries.
        self._letters: dict[str, tuple[str, ...]] = {}
        self._current = -1
        self._generation = 0
        self._workers: list[ThumbnailWorker] = []
        self._cache = ThumbnailCache()
        #: The indices the newest worker was asked for, while it runs.
        self._asked: tuple[int, ...] = ()

        # The open file's place, n / N, in a margin kept at the right end; the
        # window writes it (FolderNavMixin._update_nav_state).
        self.counter = QLabel("", self)
        self.counter.setObjectName(themes.FILE_STRIP_COUNTER)
        self.counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.counter.setToolTip("Position of the open file within its folder")
        self.counter.hide()
        # What the strip is narrowed to, in a margin kept at the left end (D6).
        self.scope = ScopeChip(self)
        self.scope.close_button.clicked.connect(self.scope_closed)
        self.scope.hide()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self._refresh_pictures)
        self.horizontalScrollBar().valueChanged.connect(
            lambda _value: self._refresh_timer.start(SCROLL_SETTLE_MS))

    # ── Public API ────────────────────────────────────────────────────────────

    @property
    def previews(self) -> list[FilePreview]:
        return list(self._previews)

    @property
    def current_index(self) -> int:
        return self._current

    @property
    def cache(self) -> ThumbnailCache:
        return self._cache

    def visible_range(self) -> tuple[int, int]:
        """The first and last index that should have a picture now.

        The squares in the viewport and :data:`LOOKAHEAD` either side; worked
        out from the fixed preview width, so it needs no widget geometry.
        """
        if not self._previews:
            return 0, -1
        step = PREVIEW_WIDTH + ROW_SPACING
        left = self.horizontalScrollBar().value() - ROW_MARGIN
        right = left + self.viewport().width()
        first = max(0, left // step - LOOKAHEAD)
        last = min(len(self._previews) - 1, right // step + LOOKAHEAD)
        return first, last

    def set_files(self, paths: list[str], current: int, captions: list[str] | None = None):
        """Show *paths*, the open file at index *current* wearing the ring,
        each captioned with its file name or, if given, its *captions* entry.

        The same list as before only moves the ring: the previews already made
        are kept, and nothing is read again.
        """
        if paths != self._paths or captions != self._captions:
            self._rebuild(paths, current, captions)
        self._set_current(current)

    @property
    def paths(self) -> list[str]:
        return list(self._paths)

    def clear(self):
        self.set_files([], -1)

    def set_scope(self, title: str | None, detail: str = ""):
        """Say at the left end what the strip is narrowed to; None: the folder."""
        if title is None:
            self.scope.hide()
        else:
            self.scope.set_text(title, detail)
            self.scope.show()
        self._set_margins()

    @property
    def scope_shown(self) -> bool:
        return not self.scope.isHidden()

    def set_slot_letters(self, letters: dict[str, tuple[str, ...]]):
        """Badge each preview with the slots showing its file, by path.

        Kept, so a folder listed again later is badged as it is built.
        """
        self._letters = dict(letters)
        for preview in self._previews:
            preview.set_letters(self._letters.get(preview.path, ()))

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
        self._refresh_timer.stop()
        self._cancel_workers()
        for worker in self._workers:
            worker.wait(5000)
        self._workers.clear()

    # ── Internals ─────────────────────────────────────────────────────────────

    def _rebuild(self, paths: list[str], current: int, captions: list[str] | None = None):
        self._generation += 1
        self._cancel_workers()
        self._paths = list(paths)
        self._captions = list(captions) if captions is not None else None
        self._current = -1
        # The previews go into a new row, built before it is shown: shown one by
        # one, a folder of two thousand took seconds to lay out. The old row,
        # and its previews, go with it.
        body, self._row = self._new_row()
        self._previews = []
        for index, path in enumerate(self._paths):
            preview = FilePreview(path, caption=captions[index] if captions else None)
            preview.set_letters(self._letters.get(path, ()))
            preview.clicked.connect(
                lambda _checked=False, p=path: self.file_requested.emit(p))
            self._row.insertWidget(self._row.count() - 1, preview)
            self._previews.append(preview)
        old = self.takeWidget()
        self.setWidget(body)
        if old is not None:
            old.deleteLater()
        # Laid out now rather than on the next pass, so the open file's preview
        # can take focus as soon as the list is built.
        body.layout().activate()
        self.counter.setVisible(bool(self._paths))
        self._set_margins()
        # Pictures once the strip has scrolled to the open file.
        QTimer.singleShot(0, self._reveal_current)

    @staticmethod
    def _new_row() -> tuple[QWidget, QHBoxLayout]:
        body = QWidget()
        body.setObjectName(themes.FILE_STRIP_BODY)
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(body)
        row.setContentsMargins(ROW_MARGIN, 0, ROW_MARGIN, 0)
        row.setSpacing(ROW_SPACING)
        row.addStretch(1)
        return body, row

    def _cancel_workers(self):
        for worker in self._workers:
            worker.cancel()
        self._asked = ()

    def _refresh_pictures(self):
        """Give the previews in range their pictures, and drop the rest.

        A picture in the cache is shown at once; the others are asked of a new
        worker, nearest the open file (or the middle of the view) first. A
        worker already making exactly those is left to finish.
        """
        if not self._previews:
            return
        first, last = self.visible_range()
        centre = self._current if first <= self._current <= last else (first + last) // 2
        wanted = []
        for index, preview in enumerate(self._previews):
            if not first <= index <= last:
                # Out of range the picture is let go; the cache may keep it.
                preview.clear_image()
            elif not preview.made:
                cached = self._cache.get(preview.path)
                if cached is ThumbnailCache.MISSING:
                    wanted.append(index)
                else:
                    preview.set_image(cached)
        if tuple(wanted) == self._asked and self._workers:
            return
        self._cancel_workers()
        if wanted:
            self._start_worker(centre, wanted)

    def _start_worker(self, centre: int, indices: list[int]):
        worker = ThumbnailWorker(self._generation, self._paths, centre, PREVIEW_SIZE,
                                 indices)
        self._asked = tuple(indices)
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
        if not self._workers:
            self._asked = ()
        worker.deleteLater()

    def _on_made(self, generation: int, index: int, image):
        if generation != self._generation or not 0 <= index < len(self._previews):
            return
        self._cache.put(self._paths[index], image)
        first, last = self.visible_range()
        if first <= index <= last:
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
        self._refresh_pictures()

    def _set_margins(self):
        self.setViewportMargins(SCOPE_WIDTH if self.scope_shown else 0, 0,
                                COUNTER_WIDTH if self._paths else 0, 0)
        self._place_counter()

    def _place_counter(self):
        viewport = self.viewport().geometry()
        self.counter.setGeometry(viewport.right() + 1, viewport.top(),
                                 COUNTER_WIDTH, viewport.height())
        self.scope.setGeometry(0, viewport.top(), SCOPE_WIDTH, viewport.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_counter()
        # Narrowing the window can push the open file's preview out of sight,
        # and widening it shows squares that have no picture yet.
        QTimer.singleShot(0, self._reveal_current)
