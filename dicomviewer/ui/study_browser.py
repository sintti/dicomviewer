"""The explorer's Studies view: a folder's files by patient, study and series
(D6, SRS-079).

The headers of every file under the folder, subfolders included, are read on
a thread of its own, never their pixel data. A progress block says how far
it has got, with Stop, which keeps what was read; the studies appear as they
are found. What was read is kept for each folder, so a later visit reads
only the files that changed.

Files are not rows here: choosing a series or a study fills the file strip,
which the window does when told.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QPoint, Qt, QThread, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QHeaderView, QLabel, QMenu, QProgressBar, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.core.study_index import (
    Grouping, HeaderIndex, PatientGroup, SeriesGroup, StudyGroup, group, scan_folder,
)
from dicomviewer.diagnostics import get_logger, path_for_log
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import ElidedLabel, plain_label

log = get_logger(__name__)

#: Where each row keeps what it stands for.
KEY_ROLE = Qt.ItemDataRole.UserRole
#: The rows that are not a patient, study or series.
OTHERS, UNREADABLE = "others", "unreadable"
KIND_PREFIX = "kind\0"
WARNING_PREFIX = "warning\0"
#: Series opened at most by one "Open in a grid" (the slots there are).
MAX_GRID = 4
#: The progress bar's height: a thin line.
BAR_HEIGHT = 3
#: The most of a row the right side ("CT, MR · 12 series") may take.
DETAIL_SHARE = 0.34
#: Room either side of the right side's text.
DETAIL_PADDING = 12
NO_FOLDER = "Open a folder, or a file, to see its studies."


class HeaderScan(QThread):
    """Reads the headers under a folder, reporting as it goes."""

    #: (scan number, files found so far while listing)
    listing = Signal(int, int)
    #: (scan number, headers read since the last report, done, total)
    read = Signal(int, object, int, int)

    def __init__(self, number: int, folder: str, index: HeaderIndex):
        super().__init__()
        self.number = number
        self.folder = folder
        self._index = index
        self._cancelled = False
        self.headers: list = []

    def cancel(self):
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def run(self):
        try:
            self.headers = scan_folder(
                self.folder, self._index, lambda: self._cancelled,
                lambda n: self.listing.emit(self.number, n),
                lambda batch, done, total: self.read.emit(self.number, list(batch),
                                                          done, total))
        except Exception as e:      # noqa: BLE001 - said in the log, not raised here
            log.error("Reading the headers under %s failed: %s: %s",
                      path_for_log(self.folder), type(e).__name__, e)


class StudyBrowser(QWidget):
    """The summary line, the progress block and the tree of studies."""

    #: A series, a study or the Other files / Not readable row was chosen, by key.
    series_chosen = Signal(str)
    study_chosen = Signal(str)
    files_chosen = Signal(str)
    #: From a row's menu: open a series in a slot (key, letter); open a
    #: study's or a scan type's series in a grid (key); show a file in Folders.
    open_in_slot = Signal(str, str)
    open_grid = Signal(str)
    show_in_folders = Signal(str)
    #: The rows were rebuilt from what has been read so far.
    regrouped = Signal()
    #: A scan ran to its end, or was stopped.
    scan_finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._folder: str | None = None
        #: What was read under each folder, kept for the session.
        self._indexes: dict[str, HeaderIndex] = {}
        #: Each folder's grouping, as last shown.
        self._groupings: dict[str, Grouping] = {}
        self._grouping = Grouping()
        self._headers: dict[str, object] = {}
        self._scan: HeaderScan | None = None
        self._scans: list[HeaderScan] = []
        self._number = 0
        self._letters: tuple[str, ...] = ("A",)
        #: Keys of the rows the user unfolded or folded, and the one selected.
        self._unfolded: set[str] = set()
        self._folded: set[str] = set()
        self._selected: str | None = None

        self.summary = ElidedLabel()
        self.summary.setObjectName(themes.MUTED_TEXT)
        self.summary.setContentsMargins(16, 2, 8, 4)
        self.summary.setAccessibleName("Studies summary")

        self.progress = QFrame()
        self.progress.setObjectName(themes.EXPLORER_PROGRESS)
        progress = QVBoxLayout(self.progress)
        progress.setContentsMargins(16, 4, 8, 6)
        progress.setSpacing(4)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.progress_label = plain_label()
        self.progress_label.setObjectName(themes.MUTED_TEXT)
        line.addWidget(self.progress_label, stretch=1)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setToolTip("Stop reading; keep what was read")
        self.stop_button.setAccessibleDescription("Stop reading headers, keeping what was read")
        self.stop_button.clicked.connect(self.stop)
        line.addWidget(self.stop_button)
        progress.addLayout(line)
        self.bar = QProgressBar()
        self.bar.setObjectName(themes.EXPLORER_BAR)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(BAR_HEIGHT)
        self.bar.setAccessibleName("Headers read")
        progress.addWidget(self.bar)
        self.progress.hide()

        self.tree = QTreeWidget()
        self.tree.setObjectName(themes.EXPLORER_TREE)
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)     # the chevrons are the icons
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(True)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setFrameShape(QFrame.Shape.NoFrame)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.setAccessibleName("Studies and series")
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        # The right side is as wide as it needs, up to DETAIL_SHARE of the
        # row: past that it gives way, and the date and name keep their room.
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_menu_requested)
        self.tree.itemClicked.connect(self._on_chosen)
        self.tree.itemActivated.connect(self._on_chosen)
        self.tree.itemExpanded.connect(lambda item: self._on_folding(item, True))
        self.tree.itemCollapsed.connect(lambda item: self._on_folding(item, False))

        self.empty = plain_label(NO_FOLDER)
        self.empty.setObjectName(themes.MUTED_TEXT)
        self.empty.setWordWrap(True)
        self.empty.setContentsMargins(16, 8, 12, 8)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.summary)
        layout.addWidget(self.progress)
        layout.addWidget(self.tree, stretch=1)
        layout.addWidget(self.empty, stretch=1)
        self._show_rows()

    # ── What it shows ────────────────────────────────────────────────────────

    @property
    def folder(self) -> str | None:
        return self._folder

    @property
    def grouping(self) -> Grouping:
        return self._grouping

    @property
    def scanning(self) -> bool:
        return self._scan is not None

    def set_slot_letters(self, letters):
        """The slots of the layout, which a series' menu offers."""
        self._letters = tuple(letters) or ("A",)

    def set_folder(self, folder: str | None):
        """Show the studies under *folder*; read it if it is another one."""
        folder = os.path.abspath(folder) if folder else None
        if folder == self._folder:
            return
        self._cancel()
        self._folder = folder
        self._unfolded.clear()
        self._folded.clear()
        self._selected = None
        self._grouping = self._groupings.get(folder, Grouping()) if folder else Grouping()
        self._fill()
        if folder:
            self.rescan()

    def rescan(self):
        """Read the folder again: only the files that changed are read."""
        if not self._folder:
            return
        self._cancel()
        self._number += 1
        index = self._indexes.setdefault(self._folder, HeaderIndex())
        self._headers = {}
        scan = HeaderScan(self._number, self._folder, index.copy())
        scan.listing.connect(self._on_listing)
        scan.read.connect(self._on_read)
        scan.finished.connect(lambda s=scan: self._on_finished(s))
        self.destroyed.connect(scan.cancel)
        self._scan = scan
        self._scans.append(scan)
        self.progress_label.setText("Listing files…")
        self.bar.setRange(0, 0)             # busy until the count is known
        self.stop_button.setEnabled(True)
        self.progress.show()
        self._show_rows()
        scan.start()

    def stop(self):
        """Stop reading, and keep what was read."""
        scan = self._scan
        if scan is None:
            return
        scan.cancel()
        self._end_scan(stopped=True)

    def shutdown(self):
        """Stop, and wait for the thread: the window is closing."""
        self._cancel()
        for scan in self._scans:
            scan.wait(5000)
        self._scans.clear()

    def _cancel(self):
        """Stop the scan running, keeping what it read for the next visit."""
        if self._scan is not None:
            self._scan.cancel()
            self._scan = None
            if self._folder:
                self._indexes.setdefault(self._folder, HeaderIndex()).update(
                    self._headers.values())
        self.progress.hide()

    # ── The scan's reports ───────────────────────────────────────────────────

    def _current(self, number: int) -> bool:
        return self._scan is not None and self._scan.number == number

    def _on_listing(self, number: int, found: int):
        if self._current(number):
            self.progress_label.setText(f"Listing files · {found:,} found")

    def _on_read(self, number: int, headers, done: int, total: int):
        if not self._current(number):
            return
        for header in headers:
            self._headers[header.path] = header
        self.progress_label.setText(f"Reading headers · {done:,} of {total:,} files")
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self._regroup()

    def _on_finished(self, scan: HeaderScan):
        if scan in self._scans:
            self._scans.remove(scan)
        scan.deleteLater()
        if self._scan is not scan:
            return                          # stopped or replaced: already ended
        if not scan.cancelled:
            # Every file was read, those removed since are gone: the whole set.
            self._headers = {h.path: h for h in scan.headers}
        self._end_scan(stopped=scan.cancelled)

    def _end_scan(self, stopped: bool):
        if self._folder:
            self._indexes.setdefault(self._folder, HeaderIndex()).update(
                self._headers.values())
        self._scan = None
        self.progress.hide()
        self._regroup()
        if stopped:
            log.info("Header scan stopped with %d files read", len(self._headers))
        self.scan_finished.emit()

    def _regroup(self):
        self._grouping = group(self._headers.values())
        if self._folder:
            self._groupings[self._folder] = self._grouping
        self._fill()

    # ── The rows ─────────────────────────────────────────────────────────────

    def _fill(self):
        """Build the rows from the grouping, keeping what was unfolded and
        the row selected."""
        tree, grouping = self.tree, self._grouping
        tree.blockSignals(True)
        try:
            tree.clear()
            for patient in grouping.patients:
                tree.addTopLevelItem(self._patient_item(patient))
            if grouping.others:
                n = len(grouping.others)
                tree.addTopLevelItem(self._item("Other files", f"{n}", OTHERS, "file",
                                                tip=f"{n} images and PDFs"))
            if grouping.unreadable:
                n = len(grouping.unreadable)
                tree.addTopLevelItem(self._item(
                    "Not readable", f"{n}", UNREADABLE, "alert",
                    tip=f"{n} file{'' if n == 1 else 's'} that could not be read as DICOM"))
            for item in self._items():
                key = item.data(0, KEY_ROLE)
                if item.childCount():
                    unfold = key in self._unfolded or (
                        key not in self._folded and key.startswith(("patient\0", KIND_PREFIX)))
                    item.setExpanded(unfold)
                    self._paint(item)
            selected = self.item_for_key(self._selected) if self._selected else None
            if selected is not None:
                tree.setCurrentItem(selected)
        finally:
            tree.blockSignals(False)
        name = os.path.basename(self._folder or "") or (self._folder or "")
        counts = f" · {grouping.summary()}"
        # A long folder name gives way; the counts stay whole.
        self.summary.setText(f"{name.upper()}{counts}" if self._folder else "", keep=counts)
        self.summary.setVisible(bool(self._folder))
        self._show_rows()
        self._size_detail()
        self.regrouped.emit()

    def _size_detail(self):
        """The right side's column: its widest text, up to DETAIL_SHARE."""
        widest = 0
        for item in self._items():
            if item.text(1):
                metrics = QFontMetrics(item.font(1))
                widest = max(widest, metrics.horizontalAdvance(item.text(1)))
        room = self.tree.viewport().width()
        width = min(widest + DETAIL_PADDING, int(room * DETAIL_SHARE)) if widest else 0
        self.tree.header().resizeSection(1, width)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._size_detail()

    def _show_rows(self):
        """The tree once there is a row; until then the progress, or why not."""
        has_rows = self.tree.topLevelItemCount() > 0
        self.tree.setVisible(has_rows)
        if not self._folder:
            self.empty.setText(NO_FOLDER)
        elif self.scanning:
            self.empty.setText("")
        else:
            self.empty.setText("No files here to group.")
        self.empty.setVisible(not has_rows and bool(self.empty.text()))

    def _item(self, text: str, right: str, key: str, icon_name: str | None = None,
              tip: str = "") -> QTreeWidgetItem:
        item = QTreeWidgetItem([text, right])
        item.setData(0, KEY_ROLE, key)
        item.setToolTip(0, tip or text)
        if right:
            item.setToolTip(1, right)
        item.setData(0, Qt.ItemDataRole.UserRole + 1, icon_name)
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        font = QFont(self.tree.font())
        font.setPixelSize(11)
        item.setFont(1, font)
        item.setForeground(1, themes.color("fg-muted"))
        self._paint(item)
        return item

    def _patient_item(self, patient: PatientGroup) -> QTreeWidgetItem:
        item = self._item(patient.label, "", patient.key)
        font = item.font(0)
        font.setWeight(QFont.Weight.DemiBold)
        item.setFont(0, font)
        item.setForeground(0, themes.color("fg-strong"))
        if patient.warning:
            warning = self._item(patient.warning, "", WARNING_PREFIX + patient.key, "alert",
                                 tip=f"{patient.warning}: " + ", ".join(patient.names))
            item.addChild(warning)
        for study in patient.studies:
            item.addChild(self._study_item(study))
        return item

    def _study_item(self, study: StudyGroup) -> QTreeWidgetItem:
        item = self._item(study.label, study.detail, study.key,
                          tip=f"{study.label}\nStudy Instance UID {study.uid or '(none)'}")
        kinds = study.kinds()
        if len(kinds) > 1:
            for kind, members in kinds:
                group_item = self._item(kind.upper(), "", f"{KIND_PREFIX}{study.key}\0{kind}",
                                        tip=f"{kind} · {len(members)} series")
                font = QFont(group_item.font(0))
                font.setPixelSize(11)
                font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
                group_item.setFont(0, font)
                group_item.setForeground(0, themes.color("fg-muted"))
                for one in members:
                    group_item.addChild(self._series_item(one))
                item.addChild(group_item)
        else:
            for one in study.series:
                item.addChild(self._series_item(one))
        return item

    def _series_item(self, series: SeriesGroup) -> QTreeWidgetItem:
        n = len(series.files)
        return self._item(series.label, f"{n}", series.key, "stack",
                          tip=f"{series.label}\n{n} file{'' if n == 1 else 's'} · "
                              f"{series.modality or 'no modality'}")

    def _items(self):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop(0)
            yield item
            stack[:0] = [item.child(i) for i in range(item.childCount())]

    def item_for_key(self, key: str | None) -> QTreeWidgetItem | None:
        if key is None:
            return None
        return next((i for i in self._items() if i.data(0, KEY_ROLE) == key), None)

    def kind_series(self, key: str) -> tuple[SeriesGroup, ...]:
        """The series of a scan-type row's key."""
        if not key.startswith(KIND_PREFIX):
            return ()
        study_key, _, kind = key[len(KIND_PREFIX):].rpartition("\0")
        study = self._grouping.find(study_key)
        if study is None:
            return ()
        return next((members for k, members in study.kinds() if k == kind), ())

    def grid_series(self, key: str) -> tuple[SeriesGroup, ...]:
        """The series "Open in a grid" opens for a study or scan-type row."""
        found = self._grouping.find(key)
        series = found.series if isinstance(found, StudyGroup) else self.kind_series(key)
        return tuple(series)

    def select_file(self, path: str | None):
        """Select the series *path* is in, unfolding down to it."""
        series = self._grouping.series_of(path) if path else None
        item = self.item_for_key(series.key) if series is not None else None
        if item is None:
            return
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self._selected = series.key
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)

    # ── Choosing ─────────────────────────────────────────────────────────────

    def _on_folding(self, item: QTreeWidgetItem, unfolded: bool):
        key = item.data(0, KEY_ROLE)
        (self._unfolded if unfolded else self._folded).add(key)
        (self._folded if unfolded else self._unfolded).discard(key)
        self._paint(item)

    def _on_chosen(self, item: QTreeWidgetItem, _column: int = 0):
        """A series or study fills the strip; a patient or a scan type folds."""
        key = item.data(0, KEY_ROLE)
        found = self._grouping.find(key)
        self._selected = key
        if isinstance(found, SeriesGroup):
            self.series_chosen.emit(key)
        elif isinstance(found, StudyGroup):
            item.setExpanded(True)
            self.study_chosen.emit(key)
        elif key in (OTHERS, UNREADABLE):
            self.files_chosen.emit(key)
        elif item.childCount():
            item.setExpanded(not item.isExpanded())

    def menu_for(self, item: QTreeWidgetItem | None) -> QMenu | None:
        """The row's menu: a series opens in a slot or shows in Folders; a
        study or scan type opens its series in a grid."""
        if item is None:
            return None
        key = item.data(0, KEY_ROLE)
        found = self._grouping.find(key)
        menu = QMenu(self)
        if isinstance(found, SeriesGroup):
            for letter in self._letters:
                action = menu.addAction(f"Open in Slot {letter}")
                action.triggered.connect(
                    lambda _checked=False, k=key, x=letter: self.open_in_slot.emit(k, x))
            menu.addSeparator()
            action = menu.addAction("Show in Folders")
            action.triggered.connect(
                lambda _checked=False, p=found.files[0]: self.show_in_folders.emit(p))
            return menu
        series = self.grid_series(key)
        if not series:
            return None
        n = len(series)
        text = (f"Open {n} Series in a Grid" if n <= MAX_GRID
                else f"Open {MAX_GRID} of {n} Series in a Grid")
        action = menu.addAction(text if n > 1 else "Open the Series")
        action.triggered.connect(lambda _checked=False, k=key: self.open_grid.emit(k))
        return menu

    def _on_menu_requested(self, pos: QPoint):
        item = self.tree.itemAt(pos) or self.tree.currentItem()
        menu = self.menu_for(item)
        if menu is None:
            return
        if self.tree.itemAt(pos) is None and item is not None:
            pos = self.tree.visualItemRect(item).center()
        menu.exec(self.tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    # ── Drawing ──────────────────────────────────────────────────────────────

    def _paint(self, item: QTreeWidgetItem):
        theme = themes.active_theme()
        name = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if item.childCount():
            name = "chevron-down" if item.isExpanded() else "chevron-right"
        if name:
            item.setIcon(0, icon(name, theme["fg"]))

    def paint_icons(self):
        """Draw the rows again in the theme in force."""
        self._fill()
