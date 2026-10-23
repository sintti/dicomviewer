"""The PACS page and its server settings (redesign step 18).

The activity rail's PACS button puts this page where the viewer was. Its
heading names the server in use, with a picker to change it or manage the
list, and says whether the last test connected. The servers dialog adds,
edits and removes servers and tests one before it is saved: a name, a
DICOMweb address, a user name and a password, which goes to the system's
password store rather than the settings. Search arrives in step 19.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMenu, QPushButton, QToolButton,
    QVBoxLayout, QWidget,
)

from dicomviewer.pacs.servers import (
    CredentialError, PacsServer, get_password, normalise_url, problem_with,
)
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import plain_label

#: What a test says before it is run, and while it runs.
NOT_TESTED = "Not tested"
TESTING = "Testing…"


class PacsPage(QWidget):
    """The PACS page: a heading with the server picker and its state."""

    #: The user picked the server with this id from the picker.
    server_chosen = Signal(str)
    #: The user asked for the servers dialog.
    manage_requested = Signal()
    #: The user asked to test the server in use.
    test_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.PACS_PAGE)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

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

        # Said in place of the search, which step 19 puts here.
        self.empty = plain_label()
        self.empty.setObjectName(themes.MUTED_TEXT)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.add_button = QPushButton("Add a server…")
        self.add_button.setDefault(True)          # filled: the one thing to do
        self.add_button.clicked.connect(self.manage_requested)
        body = QVBoxLayout()
        body.addStretch(1)
        body.addWidget(self.empty)
        body.addSpacing(12)
        body.addWidget(self.add_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        body.addStretch(2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.head)
        layout.addLayout(body, stretch=1)
        self.show_servers([], None)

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
        # Nothing to test until a server is chosen.
        self.test_button.setVisible(current is not None)
        self.test_button.setEnabled(current is not None)
        self.add_button.setVisible(not servers)
        self.empty.setText(
            "Search for studies on this server comes next." if current else
            "Add a PACS server to search its studies. The viewer talks to it "
            "over DICOMweb.")

    def show_state(self, text: str):
        """Say how the server in use answered: connected, or why not."""
        self.state.setText(f"●  {text}" if text else "")
        self.state.setToolTip(text)


class PacsServersDialog(QDialog):
    """Add, edit, remove and test PACS servers; passwords go to the keychain.

    Works on copies: nothing is kept until Save. *test* is called with a
    server and a password and returns what it said, or raises with the reason.
    """

    def __init__(self, servers: list[PacsServer], test, parent=None):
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

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        body = QHBoxLayout()
        body.addLayout(left)
        body.addWidget(self.form_widget, stretch=1)
        layout = QVBoxLayout(self)
        layout.addLayout(body, stretch=1)
        layout.addWidget(self.buttons)

        for server in self.servers:
            self.list.addItem(QListWidgetItem(server.name))
        if self.servers:
            self.list.setCurrentRow(0)
        else:
            self.add_server()

    # ── The list ─────────────────────────────────────────────────────────────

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
