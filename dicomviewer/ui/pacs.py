"""The PACS page and its server settings (redesign steps 18 and 19).

The activity rail's PACS button puts this page where the viewer was. Its
heading names the server in use, with a picker to change it or manage the
list, and says whether the last test connected. Under it, a search form
(patient name or ID, accession number, modality, study date), the studies
found, a page at a time, and the selected study's details beside them. The
page only shows and asks: the window runs the searches.

The servers dialog adds, edits and removes servers and tests one before it
is saved: a name, a DICOMweb address, a user name and a password, which goes
to the system's password store rather than the settings.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dicomviewer.pacs.query import (
    DATE_FORMAT_HINT,
    Series,
    Study,
    StudyQuery,
    parse_date_range,
)
from dicomviewer.pacs.servers import (
    CredentialError,
    PacsServer,
    get_password,
    normalise_url,
    problem_with,
)
from dicomviewer.platform import monospace_font
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import plain_label

#: The study details shown beside the results, in order.
DETAIL_FIELDS = ("Patient ID", "Birth date", "Sex", "Accession number", "Study date",
                 "Modalities", "Series", "Images", "Referring physician", "Institution",
                 "Study UID")
#: What a test says before it is run, and while it runs.
NOT_TESTED = "Not tested"
TESTING = "Testing…"


#: The results table's columns: heading, and width (0: takes what is left).
COLUMNS = (("Patient", 200), ("Patient ID", 120), ("Study date", 110), ("Mod.", 64),
           ("Description", 0), ("Series", 64), ("Images", 64))
#: Modalities offered in the search form; the design's, then other common ones.
MODALITIES = ("CT", "MR", "OPT", "OP", "CR", "DX", "US", "MG", "PT", "NM", "XA")
#: What the results area says before the first search.
PROMPT = ("Search by patient, accession number or study date; a modality "
          "narrows the search.")
NO_MATCH = "No studies match. Try fewer fields or a wider date range."
STUDY_ROLE = Qt.ItemDataRole.UserRole
GROUP_ROLE = Qt.ItemDataRole.UserRole + 1
#: The column a group's Open button sits in: Description, the widest.
OPEN_COLUMN = 4
#: Studies opened at once: one to a slot.
MAX_OPEN = 4
#: Modalities that hold no images of their own: reports, key images, states.
NOT_IMAGES = frozenset({"SR", "KO", "PR", "DOC"})
#: How long, in minutes, the PACS session lasts without activity: 15 by
#: default, a common hospital setting, until the product owner says
#: (PACS_ACCESS.md §4.6).
SESSION_MINUTES_DEFAULT = 15
SESSION_MINUTES_MIN, SESSION_MINUTES_MAX = 1, 480


def scan_type(study: Study) -> str:
    """The group a study is listed under: its first imaging modality."""
    return next((m for m in study.modalities if m not in NOT_IMAGES), "Other")


def _mono() -> QFont:
    """The fixed-pitch face at the design's 12 px, for IDs, dates and UIDs."""
    font = monospace_font(12)
    font.setPixelSize(12)
    return font


def _caption(text: str) -> QLabel:
    """A small upper-case heading, as the design's "Selected study"."""
    label = plain_label(text.upper())
    label.setObjectName(themes.MUTED_TEXT)
    font = label.font()
    font.setPixelSize(11)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
    label.setFont(font)
    return label


class PacsPage(QWidget):
    """The PACS page: the server heading, the search form, results and details."""

    #: The user picked the server with this id from the picker.
    server_chosen = Signal(str)
    #: The user asked for the servers dialog.
    manage_requested = Signal()
    #: The user asked to test the server in use.
    test_requested = Signal()
    #: The user asked to search with this StudyQuery.
    search_requested = Signal(object)
    #: The user asked for the next page of results.
    more_requested = Signal()
    #: The user asked to stop waiting for the search under way.
    stop_requested = Signal()
    #: The user asked to open these studies, one to a slot.
    open_requested = Signal(list)
    #: A study was selected whose series are to be listed (show_series).
    series_wanted = Signal(object)
    #: The user asked to open these series of this study, one to a slot.
    open_series_requested = Signal(object, list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.PACS_PAGE)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        #: The studies in the results, in the order shown.
        self.studies: list[Study] = []
        self._groups: dict[str, QTreeWidgetItem] = {}
        self._server_name = ""
        self._last_query: StudyQuery | None = None

        self.head = QFrame()
        self.head.setObjectName(themes.PACS_HEAD)
        head = QHBoxLayout(self.head)
        head.setContentsMargins(20, 14, 20, 14)
        head.setSpacing(12)
        self.title = QLabel("PACS")
        self.title.setObjectName(themes.PACS_TITLE)
        head.addWidget(self.title)
        self.picker = QToolButton()
        self.picker.setObjectName(themes.PACS_PICKER)
        self.picker.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.picker.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.picker.setAccessibleName("Choose PACS server")
        self.picker.setFixedHeight(28)
        self.picker.setMenu(QMenu(self.picker))
        head.addWidget(self.picker)
        self.state = plain_label()
        self.state.setObjectName(themes.MUTED_TEXT)
        self.state.setAccessibleName("Connection")
        head.addWidget(self.state)
        head.addStretch(1)
        self.test_button = QPushButton("Test connection")
        self.test_button.clicked.connect(self.test_requested)
        head.addWidget(self.test_button)

        # With no server: say what the page is for, and offer to add one.
        self.empty = plain_label()
        self.empty.setObjectName(themes.MUTED_TEXT)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.add_button = QPushButton("Add a server…")
        self.add_button.setDefault(True)          # filled: the one thing to do
        self.add_button.clicked.connect(self.manage_requested)
        self.no_server = QWidget()
        no_server = QVBoxLayout(self.no_server)
        no_server.addStretch(1)
        no_server.addWidget(self.empty)
        no_server.addSpacing(12)
        no_server.addWidget(self.add_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        no_server.addStretch(2)

        self.browser = QWidget()
        browser = QHBoxLayout(self.browser)
        browser.setContentsMargins(0, 0, 0, 0)
        browser.setSpacing(0)
        section = QVBoxLayout()
        section.setContentsMargins(0, 0, 0, 0)
        section.setSpacing(0)
        section.addWidget(self._build_form())
        section.addWidget(self._build_results(), stretch=1)
        browser.addLayout(section, stretch=1)
        browser.addWidget(self._build_details())

        self.body = QStackedWidget()
        self.body.addWidget(self.no_server)
        self.body.addWidget(self.browser)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.head)
        layout.addWidget(self.body, stretch=1)
        self.show_servers([], None)

    # ── Building ─────────────────────────────────────────────────────────────

    def _build_form(self) -> QFrame:
        form = QFrame()
        form.setObjectName(themes.PACS_FORM)
        grid = QGridLayout(form)
        grid.setContentsMargins(20, 14, 20, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        self.patient = QLineEdit()
        self.patient.setPlaceholderText("SMITH* or an ID")
        self.accession = QLineEdit()
        self.accession.setPlaceholderText("Any")
        self.modality = QComboBox()
        self.modality.addItem("Any", "")
        for code in MODALITIES:
            self.modality.addItem(code, code)
        self.dates = QLineEdit()
        today = date.today()
        self.dates.setPlaceholderText(
            f"{(today - timedelta(days=21)).isoformat()} – {today.isoformat()}")
        self.dates.setToolTip(DATE_FORMAT_HINT)
        fields = ((self.patient, "Patient name or ID"), (self.accession, "Accession number"),
                  (self.modality, "Modality"), (self.dates, "Study date"))
        for column, (field, name) in enumerate(fields):
            label = plain_label(name)
            label.setObjectName(themes.PACS_FIELD_LABEL)
            label.setBuddy(field)
            field.setAccessibleName(name)
            field.setFixedHeight(28)
            grid.addWidget(label, 0, column)
            grid.addWidget(field, 1, column)
            grid.setColumnStretch(column, 1)
            if isinstance(field, QLineEdit):
                field.returnPressed.connect(self.search)
        self.search_button = QPushButton("Search")
        self.search_button.setDefault(True)        # filled, as the design's
        self.search_button.setFixedHeight(28)
        self.search_button.clicked.connect(self.search)
        self.clear_button = QPushButton("Clear")
        self.clear_button.setFixedHeight(28)
        self.clear_button.clicked.connect(self.clear)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.search_button)
        buttons.addWidget(self.clear_button)
        grid.addLayout(buttons, 1, len(fields))
        # What is wrong with the form, said under it.
        self.form_problem = plain_label()
        self.form_problem.setAccessibleName("Problem")
        self.form_problem.setWordWrap(True)
        self.form_problem.hide()
        grid.addWidget(self.form_problem, 2, 0, 1, len(fields) + 1)
        return form

    def _build_results(self) -> QWidget:
        self.results = QTreeWidget()
        self.results.setObjectName(themes.PACS_RESULTS)
        self.results.setAccessibleName("Studies")
        self.results.setRootIsDecorated(True)          # the groups fold
        self.results.setIndentation(14)
        self.results.setUniformRowHeights(True)
        self.results.setAllColumnsShowFocus(True)
        self.results.setColumnCount(len(COLUMNS))
        self.results.setHeaderLabels([name.upper() for name, _ in COLUMNS])
        header = self.results.header()
        header.setStretchLastSection(False)
        header.setSectionsMovable(False)
        font = header.font()
        font.setPixelSize(11)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 106)
        header.setFont(font)
        for column, (_name, width) in enumerate(COLUMNS):
            if width:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
                self.results.setColumnWidth(column, width)
            else:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        for column in (5, 6):
            self.results.headerItem().setTextAlignment(
                column, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.results.currentItemChanged.connect(self._on_current)
        self.results.itemActivated.connect(self._on_activated)

        self.footer = QFrame()
        self.footer.setObjectName(themes.PACS_FOOTER)
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(20, 8, 20, 8)
        self.count = plain_label()
        self.count.setObjectName(themes.MUTED_TEXT)
        self.count.setAccessibleName("Studies found")
        self.count.setWordWrap(True)
        footer.addWidget(self.count, stretch=1)
        self.more_button = QPushButton("Load more")
        self.more_button.clicked.connect(self.more_requested)
        footer.addWidget(self.more_button)

        table = QWidget()
        table_layout = QVBoxLayout(table)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(0)
        table_layout.addWidget(self.results, stretch=1)
        table_layout.addWidget(self.footer)

        # Said in place of the table: before a search, while one runs, when
        # nothing matched, when it failed.
        self.message = plain_label(PROMPT)
        self.message.setObjectName(themes.MUTED_TEXT)
        self.message.setAccessibleName("Search state")
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.message_button = QPushButton()
        self.message_button.clicked.connect(self._on_message_button)
        self.message_button.hide()
        message = QWidget()
        message_layout = QVBoxLayout(message)
        message_layout.setContentsMargins(40, 0, 40, 0)
        message_layout.addStretch(1)
        message_layout.addWidget(self.message)
        message_layout.addSpacing(12)
        message_layout.addWidget(self.message_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        message_layout.addStretch(2)

        self.results_stack = QStackedWidget()
        self.results_stack.addWidget(message)
        self.results_stack.addWidget(table)
        return self.results_stack

    def _build_details(self) -> QFrame:
        self.details = QFrame()
        self.details.setObjectName(themes.PACS_DETAILS)
        self.details.setAccessibleName("Selected study")
        self.details.setFixedWidth(320)
        layout = QVBoxLayout(self.details)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QFrame()
        top.setObjectName(themes.PACS_DETAILS_HEAD)
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(16, 16, 16, 16)
        top_layout.setSpacing(2)
        top_layout.addWidget(_caption("Selected study"))
        top_layout.addSpacing(4)
        self.detail_title = plain_label()
        self.detail_title.setObjectName(themes.PACS_DETAIL_TITLE)
        self.detail_title.setWordWrap(True)
        top_layout.addWidget(self.detail_title)
        self.detail_meta = plain_label()
        self.detail_meta.setObjectName(themes.MUTED_TEXT)
        self.detail_meta.setWordWrap(True)
        top_layout.addWidget(self.detail_meta)
        layout.addWidget(top)

        # The study's series by scan type, as the board lists them; then
        # what the search said of the study; scrolled together.
        scrolled = QWidget()
        scrolled.setObjectName(themes.PACS_DETAILS_BODY)
        scrolled_layout = QVBoxLayout(scrolled)
        scrolled_layout.setContentsMargins(0, 8, 0, 0)
        scrolled_layout.setSpacing(0)
        self.series_state = plain_label()
        self.series_state.setObjectName(themes.MUTED_TEXT)
        self.series_state.setAccessibleName("Series state")
        self.series_state.setWordWrap(True)
        self.series_state.setContentsMargins(16, 4, 16, 4)
        scrolled_layout.addWidget(self.series_state)
        self.series_box = QWidget()
        self.series_layout = QVBoxLayout(self.series_box)
        self.series_layout.setContentsMargins(0, 0, 0, 0)
        self.series_layout.setSpacing(0)
        scrolled_layout.addWidget(self.series_box)
        #: The selected study's series, as listed, and the buttons opening them.
        self.series: list[Series] = []
        self._series_for = ""
        self.series_buttons: dict[str, QPushButton] = {}
        self.series_group_buttons: dict[str, QPushButton] = {}
        #: The scan types listed, in order.
        self.series_kinds: list[str] = []

        self.detail_fields: dict[str, QLabel] = {}
        fields = QWidget()
        form = QFormLayout(fields)
        form.setContentsMargins(16, 12, 16, 12)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(6)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        mono = _mono()
        for name in DETAIL_FIELDS:
            value = plain_label()
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setAccessibleName(name)
            if name in ("Patient ID", "Accession number", "Study UID"):
                value.setFont(mono)
            label = plain_label(name)
            label.setObjectName(themes.MUTED_TEXT)
            form.addRow(label, value)
            self.detail_fields[name] = value
        self.detail_body = fields
        scrolled_layout.addSpacing(8)
        scrolled_layout.addWidget(fields)
        scrolled_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName(themes.PACS_DETAILS_SCROLL)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(scrolled)
        layout.addWidget(scroll, stretch=1)

        self.detail_actions = QFrame()
        self.detail_actions.setObjectName(themes.PACS_DETAILS_ACTIONS)
        actions = QVBoxLayout(self.detail_actions)
        actions.setContentsMargins(16, 16, 16, 16)
        actions.setSpacing(8)
        self.open_study_button = QPushButton("Open in slot A")
        self.open_study_button.setDefault(True)      # filled, as the board's
        self.open_study_button.setFixedHeight(32)
        self.open_study_button.clicked.connect(
            lambda: self.selected and self.open_requested.emit([self.selected]))
        self.open_all_button = QPushButton("Open all series in a grid")
        self.open_all_button.setFixedHeight(32)
        self.open_all_button.clicked.connect(
            lambda: self.selected and self.series
            and self.open_series_requested.emit(self.selected, self.series[:MAX_OPEN]))
        # Its menu, of the layout presets, is the window's (step 23).
        self.preset_button = QPushButton("Open with a layout preset")
        self.preset_button.setFixedHeight(32)
        actions.addWidget(self.open_study_button)
        actions.addWidget(self.open_all_button)
        actions.addWidget(self.preset_button)
        layout.addWidget(self.detail_actions)
        self.show_study(None)
        return self.details

    # ── Servers ──────────────────────────────────────────────────────────────

    def show_servers(self, servers: list[PacsServer], current: PacsServer | None):
        """List *servers* in the picker, with *current* named on it."""
        menu = self.picker.menu()
        menu.clear()
        for server in servers:
            action = QAction(f"{server.name} · {server.kind}", menu)
            action.setCheckable(True)
            action.setChecked(current is not None and server.id == current.id)
            action.triggered.connect(
                lambda _checked, server_id=server.id: self.server_chosen.emit(server_id))
            menu.addAction(action)
        if servers:
            menu.addSeparator()
        manage = QAction("Manage servers…", menu)
        manage.triggered.connect(self.manage_requested)
        menu.addAction(manage)
        self.picker.setText(f"{current.name} · {current.kind}  ▾" if current
                            else "No server  ▾")
        self._server_name = current.name if current else ""
        # Nothing to test, or search, until a server is chosen.
        self.test_button.setVisible(current is not None)
        self.test_button.setEnabled(current is not None)
        self.add_button.setVisible(not servers)
        self.empty.setText(
            "Choose a server to search." if servers else
            "Add a PACS server to search its studies. The viewer talks to it "
            "over DICOMweb.")
        self.body.setCurrentWidget(self.browser if current else self.no_server)

    def show_state(self, text: str):
        """Say how the server in use answered: connected, or why not."""
        self.state.setText(f"●  {text}" if text else "")
        self.state.setToolTip(text)

    # ── The search ───────────────────────────────────────────────────────────

    def query(self) -> StudyQuery:
        """The form as a StudyQuery; raises ValueError for a date it cannot read."""
        first, last = parse_date_range(self.dates.text())
        return StudyQuery(patient=self.patient.text().strip(),
                          accession=self.accession.text().strip(),
                          modality=self.modality.currentData() or "",
                          first_day=first, last_day=last)

    def search(self):
        """Ask for a search with what the form says, or say what is wrong with it."""
        try:
            query = self.query()
        except ValueError as e:
            self.form_problem.setText(str(e))
            self.form_problem.show()
            self.dates.setFocus()
            return
        too_wide = query.problem()
        if too_wide:
            self.form_problem.setText(too_wide)
            self.form_problem.show()
            self.patient.setFocus()
            return
        self.form_problem.hide()
        self._last_query = query
        self.search_requested.emit(query)

    def clear(self):
        """Empty the form and the results."""
        for field in (self.patient, self.accession, self.dates):
            field.clear()
        self.modality.setCurrentIndex(0)
        self.form_problem.hide()
        self._last_query = None
        self.clear_results()
        self.patient.setFocus()

    def clear_results(self):
        """Back to before the first search."""
        self.studies = []
        self.results.clear()
        self._groups = {}
        self.show_study(None)
        self._say(PROMPT)

    def show_session_ended(self, text: str):
        """The session ended: what was found is gone, and *text* says why."""
        self.clear_results()
        self._say(text, "Search again" if self._last_query is not None else "")

    def _say(self, text: str, button: str = ""):
        self.message.setText(text)
        self.message_button.setText(button)
        self.message_button.setVisible(bool(button))
        self.results_stack.setCurrentIndex(0)

    def _on_message_button(self):
        if self.message_button.text() == "Stop":
            self.stop_requested.emit()
        elif self._last_query is not None:
            self.search_requested.emit(self._last_query)

    @property
    def message_text(self) -> str:
        """What the results area says, or "" while it shows the table."""
        return self.message.text() if self.results_stack.currentIndex() == 0 else ""

    def show_searching(self, more: bool = False):
        """A search, or the next page of one, has been asked for."""
        if more:
            self.more_button.setEnabled(False)
            self.more_button.setText("Loading…")
            return
        self.studies = []
        self.results.clear()
        self._groups = {}
        self.show_study(None)
        self._say(f"Searching {self._server_name}…", "Stop")

    def show_slow(self, more: bool = False):
        """The server is taking a while; say so, and that the user may stop."""
        name = self._server_name
        if more:
            self.count.setText(f"{self._found()} Still waiting for {name}…")
            return
        self._say(f"Still waiting for {name}. A wide search can take a while on "
                  f"a busy server; you can stop and narrow it.", "Stop")

    def show_stopped(self, more: bool = False):
        if more:
            self._show_footer(more=True)
        else:
            self._say("Search stopped.", "Search again")

    def show_error(self, reason: str, more: bool = False):
        """The search failed for *reason*."""
        if more:
            self._show_footer(more=True)
            self.count.setText(f"{self._found()} Could not load more. {reason}")
            self.more_button.setText("Try again")
            return
        self._say(f"Could not search. {reason}", "Try again")

    def show_studies(self, studies: list[Study], has_more: bool, more: bool = False):
        """Add *studies* to the results, each under its scan type's group,
        after those shown if *more*."""
        if not more:
            self.studies = []
            self.results.clear()
            self._groups = {}
        self.studies.extend(studies)
        mono = _mono()
        for study in studies:
            item = QTreeWidgetItem([
                study.patient, study.patient_id, study.date, study.modality,
                study.description,
                "" if study.series is None else str(study.series),
                "" if study.images is None else str(study.images)])
            item.setData(0, STUDY_ROLE, study)
            for column in (1, 2):
                item.setFont(column, mono)
            bold = item.font(3)
            bold.setWeight(QFont.Weight.DemiBold)
            item.setFont(3, bold)
            for column in (5, 6):
                item.setTextAlignment(
                    column, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setToolTip(4, study.description)
            self._group(scan_type(study)).addChild(item)
        for group in self._groups.values():
            self._label_group(group)
        if not self.studies:
            self._say(NO_MATCH)
            return
        self.results_stack.setCurrentIndex(1)
        self._show_footer(has_more)
        if not more:
            first = self.results.topLevelItem(0)
            self.results.setCurrentItem(first.child(0) if first.childCount() else first)

    def _group(self, kind: str) -> QTreeWidgetItem:
        """The group of studies of scan type *kind*, made the first time."""
        group = self._groups.get(kind)
        if group is not None:
            return group
        group = QTreeWidgetItem()
        group.setData(0, GROUP_ROLE, kind)
        group.setFlags(Qt.ItemFlag.ItemIsEnabled)        # folds; is not selected
        font = group.font(0)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 104)
        group.setFont(0, font)
        self.results.addTopLevelItem(group)
        button = QPushButton()
        button.setObjectName(themes.PACS_GROUP_OPEN)
        button.setFixedHeight(24)
        button.clicked.connect(lambda _checked=False, g=group: self.open_requested.emit(
            self.group_studies(g)[:MAX_OPEN]))
        holder = QWidget()
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.addStretch(1)
        holder_layout.addWidget(button)
        self.results.setItemWidget(group, OPEN_COLUMN, holder)
        group.setExpanded(True)
        self._groups[kind] = group
        return group

    def _label_group(self, group: QTreeWidgetItem):
        kind = group.data(0, GROUP_ROLE)
        n = group.childCount()
        group.setText(0, f"{kind} · {n} {'study' if n == 1 else 'studies'}")
        button = self.group_button(kind)
        if n == 1:
            button.setText("Open")
            button.setToolTip(f"Open the {kind} study in the active slot")
        elif n <= MAX_OPEN:
            button.setText(f"Open {n} in grid")
            button.setToolTip(f"Open the {n} {kind} studies side by side, one in each slot")
        else:
            button.setText(f"Open first {MAX_OPEN} in grid")
            button.setToolTip(f"Open the first {MAX_OPEN} of the {n} {kind} studies, "
                              f"one in each slot")
        button.setAccessibleName(f"{button.text()}: {kind}")

    def group_button(self, kind: str) -> QPushButton:
        """The Open button of the group of scan type *kind*."""
        holder = self.results.itemWidget(self._groups[kind], OPEN_COLUMN)
        return holder.findChild(QPushButton)

    def groups(self) -> list[str]:
        """The scan types shown, in order."""
        return [self.results.topLevelItem(i).data(0, GROUP_ROLE)
                for i in range(self.results.topLevelItemCount())]

    def group_item(self, kind: str) -> QTreeWidgetItem:
        return self._groups[kind]

    def group_studies(self, group: QTreeWidgetItem) -> list[Study]:
        return [group.child(i).data(0, STUDY_ROLE) for i in range(group.childCount())]

    def study_items(self) -> list[QTreeWidgetItem]:
        """Every study's row, group by group."""
        return [group.child(j)
                for i in range(self.results.topLevelItemCount())
                for group in [self.results.topLevelItem(i)]
                for j in range(group.childCount())]

    def _on_activated(self, item: QTreeWidgetItem, _column: int = 0):
        study = item.data(0, STUDY_ROLE)
        if study is not None:
            self.open_requested.emit([study])

    def _found(self) -> str:
        n = len(self.studies)
        return f"{n} {'study' if n == 1 else 'studies'} found."

    def _show_footer(self, more: bool):
        self.count.setText(self._found() + (" More on the server." if more else ""))
        self.more_button.setText("Load more")
        self.more_button.setEnabled(True)
        self.more_button.setVisible(more)

    # ── The selected study ───────────────────────────────────────────────────

    def _on_current(self, item, _previous=None):
        self.show_study(item.data(0, STUDY_ROLE) if item is not None else None)

    @property
    def selected(self) -> Study | None:
        item = self.results.currentItem()
        return item.data(0, STUDY_ROLE) if item is not None else None

    def show_study(self, study: Study | None):
        """Show *study*'s details beside the results, or say to pick one."""
        self.detail_body.setVisible(study is not None)
        self.detail_actions.setVisible(study is not None)
        self._clear_series()
        self.series_state.show()
        if study is None:
            self.detail_title.setText("")
            self.detail_meta.setText("Select a study to see its details.")
            self.series_state.setText("")
            return
        self._series_for = study.uid
        self.series_state.setText("Loading series…")
        self.open_all_button.setEnabled(False)
        self.series_wanted.emit(study)
        self.detail_title.setText(study.description or "Study without a description")
        self.detail_meta.setText(" · ".join(
            part for part in (study.patient, study.date, study.modality) if part))
        values = {
            "Patient ID": study.patient_id,
            "Birth date": study.birth_date,
            "Sex": study.sex,
            "Accession number": study.accession,
            "Study date": " ".join(p for p in (study.date, study.time) if p),
            "Modalities": study.modality,
            "Series": "" if study.series is None else str(study.series),
            "Images": "" if study.images is None else str(study.images),
            "Referring physician": study.referring,
            "Institution": study.institution,
            "Study UID": study.uid,
        }
        for name, label in self.detail_fields.items():
            label.setText(values.get(name) or "—")

    # ── The selected study's series ──────────────────────────────────────────

    def set_active_letter(self, letter: str):
        """Name the slot *Open* fills: the active one."""
        self.open_study_button.setText(f"Open in slot {letter}")

    def _clear_series(self):
        self.series = []
        self._series_for = ""
        self.series_buttons = {}
        self.series_group_buttons = {}
        self.series_kinds = []
        while self.series_layout.count():
            item = self.series_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def show_series(self, study_uid: str, series: list[Series]):
        """List *study_uid*'s series by scan type, if it is still selected."""
        if study_uid != self._series_for:
            return
        self._clear_series()
        self._series_for = study_uid
        self.series = sorted(series, key=lambda s: (s.number is None, s.number or 0))
        if not self.series:
            self.series_state.setText("The server lists no series in this study.")
            return
        self.series_state.setText("")
        self.series_state.hide()
        groups: dict[str, list[Series]] = {}
        for one in self.series:
            groups.setdefault(one.kind, []).append(one)
        for kind, members in groups.items():
            self.series_layout.addWidget(self._series_group(kind, members))
        n = len(self.series)
        self.open_all_button.setEnabled(True)
        self.open_all_button.setText("Open all series in a grid" if n <= MAX_OPEN
                                     else f"Open first {MAX_OPEN} series in a grid")

    def show_series_error(self, study_uid: str, reason: str):
        if study_uid == self._series_for:
            self.series_state.show()
            self.series_state.setText(f"Could not list the series. {reason}")

    def _series_group(self, kind: str, members: list[Series]) -> QWidget:
        group = QWidget()
        group.setAccessibleName(kind)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(16, 4, 16, 4)
        n = len(members)
        caption = _caption(f"{kind} · {n} series")
        caption.setMinimumHeight(24)        # as tall with a button as without
        head.addWidget(caption, stretch=1)
        if n > 1:               # one series: its own Open is the group's
            button = QPushButton(f"Open {n} in grid" if n <= MAX_OPEN
                                 else f"Open first {MAX_OPEN} in grid")
            button.setObjectName(themes.PACS_GROUP_OPEN)
            button.setFixedHeight(24)
            button.setAccessibleName(f"{button.text()}: {kind}")
            button.clicked.connect(lambda _checked=False, m=members:
                                   self.open_series_requested.emit(self.selected, m[:MAX_OPEN]))
            self.series_group_buttons[kind] = button
            head.addWidget(button)
        self.series_kinds.append(kind)
        layout.addLayout(head)
        for one in members:
            layout.addWidget(self._series_row(one))
        return group

    def _series_row(self, series: Series) -> QWidget:
        row = QFrame()
        row.setObjectName(themes.PACS_SERIES_ROW)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(16, 6, 16, 6)
        layout.setSpacing(12)
        thumb = plain_label(series.modality or "?")
        thumb.setObjectName(themes.PACS_SERIES_THUMB)
        thumb.setFixedSize(44, 44)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(thumb)
        text = QVBoxLayout()
        text.setSpacing(0)
        name = plain_label(series.label)
        name.setObjectName(themes.PACS_SERIES_NAME)
        name.setWordWrap(True)
        text.addWidget(name)
        count = plain_label("" if series.images is None else
                            f"{series.images} image{'' if series.images == 1 else 's'}")
        count.setObjectName(themes.MUTED_TEXT)
        text.addWidget(count)
        layout.addLayout(text, stretch=1)
        button = QPushButton("Open")
        button.setObjectName(themes.PACS_GROUP_OPEN)
        button.setFixedHeight(24)
        button.setAccessibleName(f"Open {series.label}")
        button.clicked.connect(lambda _checked=False, s=series: self.open_series_requested.emit(
            self.selected, [s]))
        self.series_buttons[series.uid] = button
        layout.addWidget(button)
        return row


class PacsServersDialog(QDialog):
    """Add, edit, remove and test PACS servers; passwords go to the keychain.

    Works on copies: nothing is kept until Save. *test* is called with a
    server and a password and returns what it said, or raises with the reason.
    """

    def __init__(self, servers: list[PacsServer], test, parent=None,
                 session_minutes: int = SESSION_MINUTES_DEFAULT):
        super().__init__(parent)
        self.setWindowTitle("PACS Servers")
        self.setMinimumWidth(620)
        self._test = test
        self.servers = [replace(s) for s in servers]
        #: Passwords the user typed, by server id: only these are saved.
        self.passwords: dict[str, str] = {}
        self.removed: list[str] = []
        self._shown: PacsServer | None = None
        self.failed = False

        self.list = QListWidget()
        self.list.setAccessibleName("Servers")
        self.list.setFixedWidth(200)
        self.list.currentRowChanged.connect(self._on_row)
        add = QPushButton("Add")
        add.clicked.connect(self.add_server)
        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(self.remove_server)
        list_buttons = QHBoxLayout()
        list_buttons.addWidget(add)
        list_buttons.addWidget(self.remove_button)
        left = QVBoxLayout()
        left.addWidget(self.list, stretch=1)
        left.addLayout(list_buttons)

        self.name = QLineEdit()
        self.name.setPlaceholderText("Hospital PACS")
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://pacs.example.org/dicom-web")
        self.user = QLineEdit()
        self.user.setPlaceholderText("Leave empty if the server asks for none")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for field, name in ((self.name, "Name"), (self.url, "Address"),
                            (self.user, "User name"), (self.password, "Password")):
            field.setAccessibleName(name)
            field.textEdited.connect(self._on_edited)
        self.test_button = QPushButton("Test connection")
        self.test_button.clicked.connect(self.test_connection)
        self.result = plain_label(NOT_TESTED)
        self.result.setObjectName(themes.MUTED_TEXT)
        self.result.setWordWrap(True)
        self.result.setAccessibleName("Test result")
        self.result_icon = QLabel()
        self.result_icon.setFixedSize(16, 16)
        result_row = QHBoxLayout()
        result_row.addWidget(self.test_button)
        result_row.addWidget(self.result_icon, alignment=Qt.AlignmentFlag.AlignTop)
        result_row.addWidget(self.result, stretch=1)
        self.form_widget = QWidget()
        form = QFormLayout(self.form_widget)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Name", self.name)
        form.addRow("Address", self.url)
        form.addRow("User name", self.user)
        form.addRow("Password", self.password)
        note = plain_label("The password is kept in the system's password store, "
                           "not in the viewer's settings.")
        note.setObjectName(themes.MUTED_TEXT)
        note.setWordWrap(True)
        form.addRow("", note)
        # What is wrong with the form, or what to beware of, as it is typed.
        self.hint = plain_label()
        self.hint.setWordWrap(True)
        self.hint.setAccessibleName("Problem")
        form.addRow("", self.hint)
        form.addRow(result_row)

        # For every server: how long the PACS session lasts untouched.
        self.session = QSpinBox()
        self.session.setRange(SESSION_MINUTES_MIN, SESSION_MINUTES_MAX)
        self.session.setValue(session_minutes)
        self.session.setSuffix(" min")
        self.session.setAccessibleName("Minutes without activity before the session ends")
        session_row = QHBoxLayout()
        session_row.addWidget(plain_label("End the PACS session after"))
        session_row.addWidget(self.session)
        session_row.addWidget(plain_label("without activity"), stretch=1)
        session_note = plain_label("Retrieved images are then closed and deleted, "
                                   "and the search results cleared.")
        session_note.setObjectName(themes.MUTED_TEXT)
        session_note.setWordWrap(True)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        body = QHBoxLayout()
        body.addLayout(left)
        body.addWidget(self.form_widget, stretch=1)
        layout = QVBoxLayout(self)
        layout.addLayout(body, stretch=1)
        layout.addLayout(session_row)
        layout.addWidget(session_note)
        layout.addWidget(self.buttons)

        for server in self.servers:
            self.list.addItem(QListWidgetItem(server.name))
        if self.servers:
            self.list.setCurrentRow(0)
        else:
            self.add_server()

    # ── The list ─────────────────────────────────────────────────────────────

    @property
    def session_minutes(self) -> int:
        return self.session.value()

    @property
    def server(self) -> PacsServer | None:
        """The server shown in the form."""
        return self._shown

    def add_server(self):
        server = PacsServer(name="New server", url="")
        self.servers.append(server)
        self.list.addItem(QListWidgetItem(server.name))
        self.list.setCurrentRow(len(self.servers) - 1)
        self.name.selectAll()
        self.name.setFocus()

    def remove_server(self):
        row = self.list.currentRow()
        if row < 0:
            return
        server = self.servers.pop(row)
        self.removed.append(server.id)
        self.passwords.pop(server.id, None)
        self.list.takeItem(row)
        if not self.servers:
            self._show(None)

    def _on_row(self, row: int):
        self._show(self.servers[row] if 0 <= row < len(self.servers) else None)

    def _show(self, server: PacsServer | None):
        self._shown = server
        self.form_widget.setEnabled(server is not None)
        self.remove_button.setEnabled(server is not None)
        self.name.setText(server.name if server else "")
        self.url.setText(server.url if server else "")
        self.user.setText(server.user if server else "")
        self.password.setText("")
        self._say(NOT_TESTED)
        if server is not None and server.id in self.passwords:
            self.password.setText(self.passwords[server.id])
        elif server is not None:
            try:
                self.password.setText(get_password(server.id))
            except CredentialError as e:
                self._say(str(e), failed=True)
        self._check()

    def _on_edited(self, _text: str = ""):
        server = self._shown
        if server is None:
            return
        server.name = self.name.text().strip()
        server.url = normalise_url(self.url.text())
        server.user = self.user.text().strip()
        self.passwords[server.id] = self.password.text()
        self.list.currentItem().setText(server.name or "Unnamed")
        self._say(NOT_TESTED)
        self._check()

    def _check(self) -> str | None:
        """Say what is wrong with the form; Save and Test only when nothing is.

        Returns the first problem with any server, which holds Save back.
        """
        problem = next((p for p in (problem_with(s.name, s.url) for s in self.servers)
                        if p), None)
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(problem is None)
        mine = problem_with(self.name.text(), self.url.text()) if self._shown else None
        self.test_button.setEnabled(self._shown is not None and mine is None)
        if mine:
            self.hint.setText(mine)
        elif self.url.text().strip().lower().startswith("http://") and self.password.text():
            self.hint.setText("This address is not encrypted: the password would be "
                              "sent as typed. Use https:// if the server offers it.")
        else:
            self.hint.setText("")
        return problem

    # ── Testing ──────────────────────────────────────────────────────────────

    def test_connection(self):
        server = self._shown
        if server is None:
            return
        self._say(TESTING)
        self.test_button.setEnabled(False)
        try:
            said = self._test(server, self.password.text())
        except Exception as e:
            self._say(f"Could not connect. {e}", failed=True)
        else:
            self._say(said)
        finally:
            self.test_button.setEnabled(True)

    def _say(self, text: str, failed: bool = False):
        self.result.setText(text)
        self.failed = failed
        theme = themes.active_theme()
        if failed:
            self.result_icon.setPixmap(icon("alert", theme["fg"]).pixmap(16, 16))
        elif text in (NOT_TESTED, TESTING):
            self.result_icon.clear()
        else:
            self.result_icon.setPixmap(icon("check", theme["fg"]).pixmap(16, 16))
