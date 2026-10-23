"""The window's PACS side: the page, the servers, testing them (step 18),
searching them (step 19), opening studies (step 20) and their series (21),
and ending the session after a while without activity (22).

A search runs on a thread of its own while the page stays usable: it says
the search is under way, and after a few seconds that the server is slow,
with a Stop button. A search the user stopped, or replaced with another,
still finishes on its thread, and its answer is dropped.
"""

import contextlib
import os
import threading

from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QProgressDialog

from dicomviewer.app.background import run_in_background
from dicomviewer.app.file_io import CANCELLED
from dicomviewer.diagnostics import get_logger
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError, StudySearch
from dicomviewer.pacs.query import series_from_json
from dicomviewer.pacs.retrieve import (
    RetrieveCancelled,
    RetrievedStudies,
    remove_stale_folders,
    retrieve,
)
from dicomviewer.pacs.servers import (
    CredentialError,
    delete_password,
    get_password,
    set_password,
)
from dicomviewer.ui.pacs import (
    MAX_OPEN,
    SESSION_MINUTES_DEFAULT,
    SESSION_MINUTES_MAX,
    SESSION_MINUTES_MIN,
    PacsServersDialog,
)

log = get_logger(__name__)

#: Minutes without activity after which the PACS session ends.
SESSION_SETTING = "pacs/session_minutes"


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
    #: A study's series listed: the listing's number, the study UID, the
    #: series, and the error if it failed.
    series = Signal(int, str, object, object)


class _ActivityWatch(QObject):
    """Tells the window of each click, key and scroll, anywhere in the app."""

    INPUT = frozenset({QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress,
                       QEvent.Type.Wheel})

    def __init__(self, on_activity, parent):
        super().__init__(parent)
        self._on_activity = on_activity

    def eventFilter(self, _watched, event):
        if event.type() in self.INPUT:
            self._on_activity()
        return False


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
        self.pacs_page.open_series_requested.connect(self.open_pacs_series)
        self._pacs_series_number = 0        # the series listing waited for
        self._pacs_answers.series.connect(self._on_pacs_series)
        self.pacs_page.series_wanted.connect(self.list_pacs_series)
        self._pacs_slow = QTimer(self)
        self._pacs_slow.setSingleShot(True)
        self._pacs_slow.timeout.connect(
            lambda: self.pacs_page.show_slow(more=self._pacs_more))
        self.pacs_page.search_requested.connect(self.search_pacs)
        self.pacs_page.more_requested.connect(self.load_more_pacs)
        self.pacs_page.stop_requested.connect(self.stop_pacs_search)
        # The session: from the first search until a while without activity.
        self._pacs_idle = QTimer(self)
        self._pacs_idle.setSingleShot(True)
        # One timer, minutes long: a coarse one may run 5% short.
        self._pacs_idle.setTimerType(Qt.TimerType.PreciseTimer)
        self._pacs_idle.timeout.connect(self._on_pacs_idle)
        self._pacs_activity = _ActivityWatch(self._pacs_touch, self)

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
            self, session_minutes=self.pacs_session_minutes)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        self.settings.setValue(SESSION_SETTING, dialog.session_minutes)
        if self._pacs_idle.isActive():
            self._pacs_idle.start(self.pacs_session_minutes * 60_000)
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
        self._start_pacs_session()
        studies = self._pacs_search.commit(found)
        self.pacs_page.show_studies(studies, self._pacs_search.has_more, more=more)
        self.pacs_page.show_state("Connected")

    # ── A study's series ─────────────────────────────────────────────────────

    def list_pacs_series(self, study) -> bool:
        """Ask the server for *study*'s series, off the UI thread; the page
        lists them when they come, if the study is still the one selected."""
        self._pacs_series_number += 1
        server = self.pacs_servers.current()
        if study is None or server is None:
            return False
        number, answers = self._pacs_series_number, self._pacs_answers
        try:
            password = get_password(server.id)
        except CredentialError as e:
            self.pacs_page.show_series_error(study.uid, str(e))
            return False
        client = DicomWebClient(server.url, server.user, password)

        def work():
            try:
                found = [one for one in map(series_from_json, client.series_of(study.uid))
                         if one]
                error = None
            except Exception as e:      # said on the page, not raised on a thread
                found, error = None, e
            try:
                answers.series.emit(number, study.uid, found, error)
            except RuntimeError:        # the window closed while it ran
                pass

        threading.Thread(target=work, name="PACS series", daemon=True).start()
        return True

    def _on_pacs_series(self, number: int, study_uid: str, found, error):
        if number != self._pacs_series_number:
            return                      # another study was selected since
        if error is None:
            self.pacs_page.show_series(study_uid, found)
            return
        if isinstance(error, DicomWebError):
            reason = str(error)
        else:
            log.error("Listing a study's series failed", exc_info=error)
            reason = f"Something went wrong ({type(error).__name__})."
        self.pacs_page.show_series_error(study_uid, reason)

    # ── Opening ──────────────────────────────────────────────────────────────

    def open_pacs_studies(self, studies) -> bool:
        """Retrieve *studies* (at most four) and open one in each slot.

        One study opens in the active slot; more set the layout to as many
        slots and fill them in order. Every study is retrieved whole before
        any is opened; if one fails, or the user cancels, none is.
        """
        studies = list(studies)[:MAX_OPEN]
        files = self._retrieve_for_opening([(study, None) for study in studies])
        if files is None:
            return False
        return self._open_in_slots([min(f for one in got.values() for f in one)
                                    for got in files])

    def open_pacs_series(self, study, series) -> bool:
        """Retrieve these *series* of *study* (at most four) and open one in
        each slot, as :meth:`open_pacs_studies` opens studies."""
        series = list(series)[:MAX_OPEN]
        if not series:
            return False
        files = self._retrieve_for_opening([(study, series)])
        if files is None:
            return False
        return self._open_in_slots([files[0][one.uid][0] for one in series])

    def _open_in_slots(self, paths: list[str]) -> bool:
        """Open each of *paths* in a slot: one in the active slot, more in
        as many slots, A first. The PACS page gives way to the viewer."""
        self.set_pacs_shown(False)
        if len(paths) > 1:
            self.set_slot_layout(len(paths), remember=False)
            targets = self.slots[:len(paths)]
        else:
            targets = [self.active_slot]
        for slot, path in zip(targets, paths):
            self.activate_slot(slot)
            if self.load_file(path, recent=False) == CANCELLED:
                break           # kept unsaved edits: the rest stay closed too
        self.activate_slot(targets[0])
        return True

    def _retrieve_for_opening(self, jobs) -> list[dict[str, list[str]]] | None:
        """Retrieve each (study, series or None for all) of *jobs* into the
        study's folder; return each job's files by series UID, or None if it
        could not be done (and said why) or was cancelled."""
        server = self.pacs_servers.current()
        if not jobs or server is None or self._pacs_retrieving:
            return None
        try:
            password = get_password(server.id)
        except CredentialError as e:
            QMessageBox.warning(self, "Could Not Open Study", str(e))
            return None
        client = DicomWebClient(server.url, server.user, password)
        store = self.pacs_retrieved
        folders = [store.folder_for(
            study.uid, "-".join(p for p in (study.date, study.modality) if p) or "study")
            for study, _series in jobs]
        have = [store.have(folder) for folder in folders]
        taken = [store.taken(folder) for folder in folders]
        n = len(jobs)
        cancelled = threading.Event()
        answers = self._pacs_answers
        what = (("the study" if jobs[0][1] is None else "the series") if n == 1
                else f"{n} studies")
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
            results, error, fresh = [], None, []
            try:
                for index, ((study, series), folder, got, used) in enumerate(
                        zip(jobs, folders, have, taken)):
                    def report(done, total, index=index):
                        answers.progress.emit(index, done, total)
                    if series is None:
                        series = [one for one in map(series_from_json,
                                                     client.series_of(study.uid)) if one]
                        if not series:
                            raise DicomWebError("The server lists no series in this study.")
                    new = retrieve(client, study.uid, folder, series, report,
                                   cancelled.is_set, skip=got, taken=used)
                    fresh.extend(f for files in new.values() for f in files)
                    results.append((series, {**got, **new}))
            except BaseException as e:      # said on the UI thread
                error = e
                for path in fresh:              # an open is whole, or nothing
                    with contextlib.suppress(OSError):
                        os.remove(path)
                for folder in folders:
                    with contextlib.suppress(OSError):
                        folder.rmdir()          # only those left empty
            try:
                answers.retrieved.emit(results, error)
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
            self._start_pacs_session()
            for folder, (series, files) in zip(folders, outcome["files"]):
                store.keep(folder, series, files, source=server.name)
            return [files for _series, files in outcome["files"]]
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

    # ── The session ──────────────────────────────────────────────────────────

    @property
    def pacs_session_minutes(self) -> int:
        """How long the PACS session lasts without activity (the setting)."""
        try:
            minutes = int(self.settings.value(SESSION_SETTING, SESSION_MINUTES_DEFAULT))
        except (TypeError, ValueError):
            minutes = SESSION_MINUTES_DEFAULT
        return min(max(minutes, SESSION_MINUTES_MIN), SESSION_MINUTES_MAX)

    @property
    def pacs_session_open(self) -> bool:
        """Whether a PACS session is running: there are results or images."""
        return self._pacs_idle.isActive()

    def _start_pacs_session(self):
        """Something came from the PACS: it all goes after a while untouched."""
        if not self._pacs_idle.isActive():
            QApplication.instance().installEventFilter(self._pacs_activity)
        self._pacs_idle.start(self.pacs_session_minutes * 60_000)

    def _pacs_touch(self):
        if self._pacs_idle.isActive():
            self._pacs_idle.start()         # from now, as long again

    def _on_pacs_idle(self):
        if self._pacs_retrieving:           # a long retrieve is not idleness
            self._pacs_idle.start()
            return
        # A dialog left open, an edit or Save As on a retrieved file, say, is
        # cancelled first, and the session ends once its caller has seen the
        # cancel: ended under it, the caller would go on to a closed file.
        if self._cancel_modal_dialogs():
            QTimer.singleShot(0 if self._no_modal() else 1000, self._on_pacs_idle)
            return
        minutes = self.pacs_session_minutes
        log.info("PACS session ended after %d minutes without activity", minutes)
        edited = any(slot.document.modified and self.pacs_retrieved.holds(slot.document.path)
                     for slot in self.slots if slot.document.path)
        self.end_pacs_session(
            f"The PACS session ended after {minutes} minute{'s' if minutes != 1 else ''} "
            "without activity. Its images were closed and deleted"
            + (", including unsaved changes." if edited else "."))

    @staticmethod
    def _no_modal() -> bool:
        modal = QApplication.activeModalWidget()
        return modal is None or not modal.isVisible()

    def _cancel_modal_dialogs(self) -> bool:
        """Cancel every modal dialog open; True if there was one."""
        app = QApplication.instance()
        found = False
        for _ in range(16):                 # dialogs opened from dialogs
            modal = app.activeModalWidget() if app is not None else None
            if modal is None or not modal.isVisible():
                break
            found = True
            if isinstance(modal, QDialog):
                modal.reject()
            else:
                modal.close()
            if modal.isVisible():           # one that will not go: leave it be
                break
        return found

    def end_pacs_session(self, reason: str = ""):
        """Close every slot showing a retrieved image, delete what was
        retrieved and clear the results, unasked: patient data does not stay
        on screen, or on disk, for whoever comes to the computer next.
        Local files stay open. *reason* is said on the page and status bar."""
        self._pacs_idle.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self._pacs_activity)
        active = self.active_slot
        for slot in self.slots:
            if slot.document.path and self.pacs_retrieved.holds(slot.document.path):
                self.activate_slot(slot, reveal=False)
                self._close_file()          # unsaved edits too: it is the rule
        self.activate_slot(active, reveal=False)
        self.pacs_retrieved.discard()
        self._forget_pacs_search()
        if reason:
            self.pacs_page.show_session_ended(reason)
            self.status_bar.showMessage(reason)
