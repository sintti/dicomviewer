"""The window's PACS side: the page, the servers, testing them (step 18) and
searching them (step 19).

A search runs on a thread of its own while the page stays usable: it says
the search is under way, and after a few seconds that the server is slow,
with a Stop button. A search the user stopped, or replaced with another,
still finishes on its thread, and its answer is dropped.
"""

import shutil
import threading

from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QMessageBox, QProgressDialog

from dicomviewer.app.background import run_in_background
from dicomviewer.app.file_io import CANCELLED
from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError, StudySearch
from dicomviewer.pacs.retrieve import (
    RetrieveCancelled,
    RetrievedStudies,
    remove_stale_folders,
    retrieve_study,
)
from dicomviewer.pacs.servers import (
    CredentialError,
    delete_password,
    get_password,
    set_password,
)
from dicomviewer.ui.pacs import MAX_OPEN, PacsServersDialog

log = get_logger(__name__)


def connect(parent, server, password: str) -> str:
    """Test *server* off the UI thread; return what it said or raise why not."""
    client = DicomWebClient(server.url, server.user, password)
    return run_in_background(parent, f"Connecting to {server.name}…", client.test)


class _Answers(QObject):
    """Carries a search or retrieve thread's answer back to the UI thread."""

    #: The search's number, the studies found, and the error if it failed.
    page = Signal(int, object, object)
    #: Retrieving: which study, images written, images expected (0: unknown).
    progress = Signal(int, int, int)
    #: Retrieved: each study's files, or the error that stopped it.
    retrieved = Signal(object, object)


class PacsMixin:
    """Switching to the PACS page, the servers it works with, and searching."""

    #: Replaced in tests, which have no server to reach.
    pacs_connect = staticmethod(connect)
    #: Studies asked for at a time, for each patient key.
    PACS_PAGE_SIZE = 50
    #: How long a search runs before the page says the server is slow.
    PACS_SLOW_AFTER_MS = 2000

    def _init_pacs_search(self):
        self._pacs_search: StudySearch | None = None
        self._pacs_number = 0               # the search, or page, waited for
        self._pacs_more = False             # whether that is a further page
        self._pacs_waiting = False
        self._pacs_answers = _Answers(self)
        self._pacs_answers.page.connect(self._on_pacs_page)
        #: Where retrieved studies are written; deleted as the window closes.
        self.pacs_retrieved = RetrievedStudies()
        # What a crashed or killed viewer left behind goes, off the UI thread.
        threading.Thread(target=remove_stale_folders, name="PACS clean-up",
                         daemon=True).start()
        self._pacs_retrieving = False
        self.pacs_page.open_requested.connect(self.open_pacs_studies)
        self._pacs_slow = QTimer(self)
        self._pacs_slow.setSingleShot(True)
        self._pacs_slow.timeout.connect(
            lambda: self.pacs_page.show_slow(more=self._pacs_more))
        self.pacs_page.search_requested.connect(self.search_pacs)
        self.pacs_page.more_requested.connect(self.load_more_pacs)
        self.pacs_page.stop_requested.connect(self.stop_pacs_search)

    @property
    def pacs_searching(self) -> bool:
        """Whether a search, or a further page, is being waited for."""
        return self._pacs_waiting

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
            # would then wear its focus ring as if chosen: to the search when
            # there is a server to search.
            page = self.pacs_page
            (page.patient if self.pacs_servers.current() else page.picker).setFocus()
        else:
            self.workspace.setCurrentWidget(self.viewer_page)
            self.set_explorer_shown(getattr(self, "_explorer_before_pacs", False),
                                    remember=False)
            self._focus_open_file()

    def _show_pacs_servers(self):
        self.pacs_page.show_servers(self.pacs_servers.servers(), self.pacs_servers.current())

    def choose_pacs_server(self, server_id: str):
        changed = (self.pacs_servers.current() is None
                   or self.pacs_servers.current().id != server_id)
        self.pacs_servers.set_current(server_id)
        self._show_pacs_servers()
        self.pacs_page.show_state("")
        if changed:
            self._forget_pacs_search()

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
            self._forget_pacs_search()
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

    # ── Searching ────────────────────────────────────────────────────────────

    def search_pacs(self, query) -> bool:
        """Start searching the server in use for *query*. False if it cannot."""
        server = self.pacs_servers.current()
        if server is None:
            return False
        try:
            password = get_password(server.id)
        except CredentialError as e:
            self.pacs_page.show_error(str(e))
            return False
        client = DicomWebClient(server.url, server.user, password)
        self._pacs_search = StudySearch(client, query, self.PACS_PAGE_SIZE)
        self._run_pacs_page(more=False)
        return True

    def load_more_pacs(self) -> bool:
        """Ask for the next page of the search shown. False if there is none."""
        search = self._pacs_search
        if search is None or not search.has_more or self._pacs_waiting:
            return False
        self._run_pacs_page(more=True)
        return True

    def stop_pacs_search(self):
        """Stop waiting: the answer, when it comes, is dropped."""
        if not self._pacs_waiting:
            return
        self._pacs_number += 1
        self._pacs_waiting = False
        self._pacs_slow.stop()
        self.pacs_page.show_stopped(more=self._pacs_more)

    def _forget_pacs_search(self):
        """Another server: what was found on the last one goes."""
        self._pacs_number += 1
        self._pacs_waiting = False
        self._pacs_slow.stop()
        self._pacs_search = None
        self.pacs_page.clear_results()

    def _run_pacs_page(self, more: bool):
        self._pacs_number += 1
        number, search, answers = self._pacs_number, self._pacs_search, self._pacs_answers
        state = search.snapshot()           # here, where commit runs
        self._pacs_more = more
        self._pacs_waiting = True
        self.pacs_page.show_searching(more=more)
        self._pacs_slow.start(self.PACS_SLOW_AFTER_MS)

        def work():
            try:
                found, error = search.fetch(state), None    # changes nothing
            except Exception as e:      # said on the page, not raised on a thread
                found, error = None, e
            try:
                answers.page.emit(number, found, error)
            except RuntimeError:        # the window closed while it ran
                pass

        threading.Thread(target=work, name="PACS search", daemon=True).start()

    def _on_pacs_page(self, number: int, found, error):
        if number != self._pacs_number:
            return                      # stopped, or replaced by a newer one
        self._pacs_waiting = False
        self._pacs_slow.stop()
        more = self._pacs_more
        if error is not None:
            if isinstance(error, DicomWebError):
                reason = str(error)
            else:
                log.exception("PACS search failed", exc_info=error)
                reason = f"Something went wrong ({type(error).__name__})."
            self.pacs_page.show_error(reason, more=more)
            self.pacs_page.show_state("Search failed")
            return
        # Only the answer waited for moves the search on; a stopped one is
        # dropped above, and its page is asked for again.
        studies = self._pacs_search.commit(found)
        self.pacs_page.show_studies(studies, self._pacs_search.has_more, more=more)
        self.pacs_page.show_state("Connected")

    # ── Opening ──────────────────────────────────────────────────────────────

    def open_pacs_studies(self, studies) -> bool:
        """Retrieve *studies* (at most four) and open one in each slot.

        One study opens in the active slot; more set the layout to as many
        slots and fill them in order. Every study is retrieved whole before
        any is opened; if one fails, or the user cancels, none is.
        """
        studies = list(studies)[:MAX_OPEN]
        server = self.pacs_servers.current()
        if not studies or server is None or self._pacs_retrieving:
            return False
        try:
            password = get_password(server.id)
        except CredentialError as e:
            QMessageBox.warning(self, "Could Not Open Study", str(e))
            return False
        files = self._retrieve_pacs_studies(
            DicomWebClient(server.url, server.user, password), studies)
        if files is None:
            return False

        self.set_pacs_shown(False)
        if len(files) > 1:
            self.set_slot_layout(len(files), remember=False)
            targets = self.slots[:len(files)]
        else:
            targets = [self.active_slot]
        for slot, study_files in zip(targets, files):
            self.activate_slot(slot)
            if self.load_file(study_files[0], recent=False) == CANCELLED:
                break           # kept unsaved edits: the rest stay closed too
        self.activate_slot(targets[0])
        return True

    def _retrieve_pacs_studies(self, client, studies) -> list[list[str]] | None:
        """Each study's files, retrieved off the UI thread behind a progress
        dialog with Cancel; None if cancelled or failed (and said why)."""
        n = len(studies)
        folders = [self.pacs_retrieved.new_folder(
            "-".join(p for p in (s.date, s.modality) if p) or "study") for s in studies]
        cancelled = threading.Event()
        answers = self._pacs_answers
        what = "the study" if n == 1 else f"{n} studies"
        dialog = QProgressDialog(f"Retrieving {what} from {self.pacs_servers.current().name}…",
                                 "Cancel", 0, 0, self)
        dialog.setWindowTitle("Opening from PACS")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoReset(False)
        dialog.setAutoClose(False)

        def on_cancel():
            # The dialog stays up, holding the window, until the thread has
            # stopped: it stops between chunks, after deleting what it wrote.
            cancelled.set()
            dialog.setLabelText("Cancelling…")
            dialog.setCancelButton(None)
            dialog.show()

        dialog.canceled.connect(on_cancel)

        def on_progress(index, done, total):
            if cancelled.is_set():
                return
            images = f"{done} of {total} images" if total else f"{done} images"
            dialog.setLabelText(f"Retrieving study {index + 1} of {n}: {images}…"
                                if n > 1 else f"Retrieving the study: {images}…")
            dialog.setMaximum(total)
            dialog.setValue(min(done, total) if total else 0)

        outcome = {}
        loop = QEventLoop()

        def on_retrieved(files, error):
            outcome["files"], outcome["error"] = files, error
            loop.quit()

        answers.progress.connect(on_progress)
        answers.retrieved.connect(on_retrieved)

        def work():
            files, error = [], None
            try:
                for index, (study, folder) in enumerate(zip(studies, folders)):
                    def report(done, total, index=index):
                        answers.progress.emit(index, done, total)
                    files.append(retrieve_study(client, study.uid, folder, report,
                                                cancelled.is_set))
            except BaseException as e:      # said on the UI thread
                error = e
            try:
                answers.retrieved.emit(files, error)
            except RuntimeError:            # the window closed meanwhile
                pass

        self._pacs_retrieving = True
        try:
            threading.Thread(target=work, name="PACS retrieve", daemon=True).start()
            dialog.show()
            loop.exec()
        finally:
            self._pacs_retrieving = False
            answers.progress.disconnect(on_progress)
            answers.retrieved.disconnect(on_retrieved)
            dialog.reset()
            dialog.hide()
            dialog.deleteLater()

        error = outcome.get("error")
        if error is None:
            return outcome["files"]
        for folder in folders:              # a study is opened whole or not at all
            shutil.rmtree(folder, ignore_errors=True)
        if isinstance(error, RetrieveCancelled):
            return None
        if isinstance(error, DicomWebError):
            reason = str(error)
        else:
            log.error("PACS retrieve failed", exc_info=error)
            reason = f"Something went wrong ({type(error).__name__})."
        QMessageBox.warning(self, "Could Not Open Study",
                            f"The study could not be retrieved. {reason}")
        return None
