"""The window's PACS side: the page, the servers, and testing them (step 18)."""

from PySide6.QtWidgets import QDialog, QMessageBox

from dicomviewer.app.background import run_in_background
from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError
from dicomviewer.pacs.servers import (
    CredentialError, delete_password, get_password, set_password,
)
from dicomviewer.ui.pacs import PacsServersDialog

log = get_logger(__name__)


def connect(parent, server, password: str) -> str:
    """Test *server* off the UI thread; return what it said or raise why not."""
    client = DicomWebClient(server.url, server.user, password)
    return run_in_background(parent, f"Connecting to {server.name}…", client.test)


class PacsMixin:
    """Switching to the PACS page, and the servers it works with."""

    #: Replaced in tests, which have no server to reach.
    pacs_connect = staticmethod(connect)

    @property
    def pacs_shown(self) -> bool:
        return self.workspace.currentWidget() is self.pacs_page

    def set_pacs_shown(self, shown: bool):
        """Show the PACS page in place of the viewer, or the viewer again.

        The explorer belongs to the viewer: it closes with it and comes back
        as it was.
        """
        shown = bool(shown)
        self.pacs_button.setChecked(shown)
        if shown == self.pacs_shown:
            return
        if shown:
            self._explorer_before_pacs = self.explorer_shown
            self.set_explorer_shown(False, remember=False)
            self.workspace.setCurrentWidget(self.pacs_page)
            self._show_pacs_servers()
            # Focus goes to the page, not on to the next rail button, which
            # would then wear its focus ring as if chosen.
            self.pacs_page.picker.setFocus()
        else:
            self.workspace.setCurrentWidget(self.viewer_page)
            self.set_explorer_shown(getattr(self, "_explorer_before_pacs", False),
                                    remember=False)
            self._focus_open_file()

    def _show_pacs_servers(self):
        self.pacs_page.show_servers(self.pacs_servers.servers(), self.pacs_servers.current())

    def choose_pacs_server(self, server_id: str):
        self.pacs_servers.set_current(server_id)
        self._show_pacs_servers()
        self.pacs_page.show_state("")

    def manage_pacs_servers(self) -> bool:
        """Open the servers dialog; keep what it saved. True if saved."""
        store = self.pacs_servers
        dialog = PacsServersDialog(
            store.servers(), lambda server, password: self.pacs_connect(dialog, server, password),
            self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        before = store.current()
        store.save(dialog.servers)
        problems = []
        for server_id in dialog.removed:
            try:
                delete_password(server_id)
            except CredentialError as e:
                problems.append(str(e))
        for server_id, password in dialog.passwords.items():
            if server_id in dialog.removed:
                continue
            try:
                set_password(server_id, password)
            except CredentialError as e:
                problems.append(str(e))
        if problems:
            QMessageBox.warning(self, "Password Not Saved", problems[0])
        if dialog.server is not None:
            store.set_current(dialog.server.id)
        self._show_pacs_servers()
        after = store.current()
        if before is None or after is None or before != after:
            self.pacs_page.show_state("")
        return True

    def test_pacs_server(self) -> bool:
        """Try the server in use, and say on the page how it answered."""
        server = self.pacs_servers.current()
        if server is None:
            return False
        try:
            said = self.pacs_connect(self, server, get_password(server.id))
        except (CredentialError, DicomWebError) as e:
            self.pacs_page.show_state(f"Could not connect. {e}")
            return False
        self.pacs_page.show_state(said)
        return True
