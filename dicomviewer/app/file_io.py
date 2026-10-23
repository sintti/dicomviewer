"""File opening, tag-edit dispatch, dirty state and saving.

A mixin rather than a collaborator: every method here needs the window's
widgets and acts as the parent of the modal dialogs it raises, and keeping
the methods on the window preserves the names the rest of the app calls.
"""

import contextlib
import os
import tempfile
from pathlib import Path

import pydicom
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QMessageBox,
    QTreeWidgetItem,
)

from dicomviewer.app.background import run_in_background
from dicomviewer.core.history import (
    SEQUENCE_EDITOR, TAGS, change_for, snapshot, unchanged, unsaved_text,
)
from dicomviewer.core.paths import DICOM, IMAGE_EXTS, PDF_EXTS, file_kind
from dicomviewer.core.validate import validate
from dicomviewer.core.values import set_element_value, tag_str
from dicomviewer.diagnostics import (
    context_summary,
    describe_dataset,
    get_logger,
    path_for_log,
)
from dicomviewer.editing import editing_enabled
from dicomviewer.render.plain import prepare_plain_file, type_label
from dicomviewer.ui.image_panel import PreparedImage, prepare_image
from dicomviewer.ui.tag_edit_dialog import TagEditDialog

log = get_logger(__name__)


def _read_and_prepare(path: str):
    """Read *path* and decode its image: the slow half of opening a file.

    Runs on a worker thread, so it touches no widget. A failure to read
    raises; a failure to decode is returned in place of the image, for the
    image panel's own guard to report, because the tags may still be shown.
    An image or a PDF (step 24) has no dataset: None in its place.
    """
    if file_kind(path) != DICOM:
        return None, prepare_plain_file(path), None
    ds = pydicom.dcmread(path, force=True)
    # Before anything converts an element: the rules need each VR as stored,
    # and the image and the tag tree convert what they read (SRS-046).
    validation = _validated(ds)
    try:
        prepared = prepare_image(ds)
    except Exception as e:
        prepared = e
    return ds, prepared, validation


def _validated(ds, previous=None):
    """Run the SRS-046 rules on *ds* and log the counts; None if the run fails."""
    try:
        result = validate(ds, previous)
    except Exception as e:          # noqa: BLE001 - never costs the file its display
        log.error("Validation failed: %s", type(e).__name__)
        return None
    log.info("Validation: %s", result.summary())
    return result


#: Where a file opened from disk came from, as the slot header and status say.
LOCAL_SOURCE = "Local file"
#: Said in the status bar while a file is open. The product owner has not
#: yet said whether the viewer is for diagnosis (PACS_ACCESS.md §4.5); until
#: then it says it is not. Empty says nothing.
INTENDED_USE_NOTICE = "Not for diagnostic use"


#: What load_file did, for a caller that needs to know: folder navigation steps
#: past a file that could not be opened rather than stopping on it.
OPENED, FAILED, CANCELLED, DEFERRED = "opened", "failed", "cancelled", "deferred"


def _new_file_mode() -> int:
    """The mode open() would give a new file: 0666 less the process umask."""
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


class FileIoMixin:
    """Opening, editing and saving the dataset shown by the window."""

    #: Set while Revert File reads the file again: its edits are not asked about.
    _reverting = False

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open DICOM File", "",
            "DICOM Files (*.dcm *.DCM *.dicom *.DICOM);;"
            f"Images and PDFs ({' '.join('*' + e for e in sorted(IMAGE_EXTS | PDF_EXTS))});;"
            "All Files (*)"
        )
        if path:
            self.clear_strip_scope()        # Open File shows its folder (D6)
            self.load_file(path)

    def load_file(self, path: str, recent: bool = True) -> str:
        """Open *path*; return OPENED, FAILED, CANCELLED or DEFERRED.

        Not *recent*, it stays off the recent files: a study retrieved from a
        PACS lives in a temporary folder that is gone when the window closes.
        """
        path = str(Path(path).resolve())
        if not os.path.isfile(path):
            log.warning("File not found: %s", path_for_log(path))
            QMessageBox.warning(self, "File Not Found", f"Could not find:\n{path}")
            # A recent-files entry is checked here, when it is used, rather than
            # all of them on every open: one on a disconnected share would
            # otherwise stall each open until the network gave up.
            self._forget_recent(path)
            return FAILED

        # One file at a time. A request that arrives while one is being read
        # (an operating-system open event, which is not held back as user
        # input is) is opened once the first is done.
        if self._loading:
            self._pending_open = path
            return DEFERRED
        self._loading = True
        try:
            ds, prepared, validation = run_in_background(
                self, f"Opening {os.path.basename(path)}…",
                lambda: _read_and_prepare(path))
        except Exception as e:
            log.error("Could not read %s: %s: %s",
                      path_for_log(path), type(e).__name__, e)
            QMessageBox.critical(self, "Error Reading File", f"Could not read DICOM file:\n{e}")
            return FAILED
        finally:
            self._loading = False
            if self._pending_open is not None:
                pending, self._pending_open = self._pending_open, None
                QTimer.singleShot(0, lambda: self.load_file(pending))

        # Every way of switching files funnels through here, so this is the single
        # place the unsaved-edit guard has to run. It no-ops when nothing is dirty.
        # It runs once the new file has been read, so a file that cannot be
        # opened never costs the user the edits they were asked to give up.
        if not self._confirm_discard_if_modified():
            return CANCELLED

        # The per-file half of a diagnostics report: what kind of file this is,
        # written how and by what, recorded once here so that a later problem
        # can be read against it and the Recent Problems dialog can carry it.
        if ds is None:
            self._open_plain(path, prepared, recent)
            return OPENED
        self.document.open(ds, path, describe_dataset(ds, path), self._source_of(path),
                           validation=validation)
        log.info("Opened %s", context_summary(self._dataset_context))
        self._show_title()

        # Each panel is filled on its own guard: one that cannot show this file
        # says so in place, and the rest of the switch -- status bar, Save,
        # recent files, folder navigation -- still happens, so the window never
        # describes two files at once.
        self._fill_panel("tag tree", lambda: self._populate_tags(ds),
                         lambda e: self._show_tree_error(e))
        self._fill_panel("header strip", lambda: self.header_strip.load_dataset(ds),
                         lambda e: self.header_strip.load_dataset(None))
        self._fill_panel("image panel", lambda: self._show_image(prepared),
                         lambda e: self.image_panel._show_render_error(
                             f"Cannot render image:\n{e}"))
        has_sector_data = self._fill_panel(
            "sector panel", lambda: self._sector_panel.load_dataset(ds),
            lambda e: self._sector_panel.clear())
        # Show whichever tab is more useful for this file; Sector Analysis
        # only exists for a file with Topcon's sector data (SRS-082).
        self._show_sector_tab(bool(has_sector_data))
        self._right_tabs.setCurrentIndex(1 if has_sector_data else 0)

        self._update_export_actions()
        if self.editing_enabled:
            self.save_action.setEnabled(True)
            self.save_as_action.setEnabled(True)

        self.status_bar.clearMessage()      # a session-ended notice, say
        self._show_status()
        # The counts are the whole signal: the panel is not opened (D1).
        self._mark_findings()
        # A retrieved study, opened from the PACS page or stepped to in the
        # strip, is in a folder that goes when the window closes.
        if recent and not self.pacs_retrieved.holds(path):
            self._add_to_recent(path)
        self._scan_folder(path)
        self._focus_open_file()
        self._show_applicable_tools()
        return OPENED

    def _open_plain(self, path: str, prepared: PreparedImage, recent: bool):
        """Show an image or a PDF (step 24): in the slot as a scan is, with no
        tags, header, sector analysis, window/level or Save, none of which it
        has; the tags panel says so."""
        label = type_label(path, len(prepared.frames) if prepared.is_pdf else None)
        context = {"File": path_for_log(path), "Type": label}
        with contextlib.suppress(OSError):
            context["Bytes"] = f"{os.path.getsize(path):,}"
        self.document.open(None, path, context, self._source_of(path),
                           kind=file_kind(path), label=label)
        log.info("Opened %s", context_summary(context))
        self._show_title()
        self._show_no_tags(f"A {label.split(',')[0]} has no DICOM tags.")
        self.header_strip.load_dataset(None)
        self._fill_panel("image panel", lambda: self._show_image(prepared),
                         lambda e: self.image_panel._show_render_error(
                             f"Cannot show the file:\n{e}"))
        self._sector_panel.clear()
        self._show_sector_tab(False)
        self._update_export_actions()
        for action in (self.save_action, self.save_as_action):
            if action is not None:
                action.setEnabled(False)
        self.status_bar.clearMessage()
        self._show_status()
        self._forget_cleared_filter()
        self._mark_findings()
        if recent and not self.pacs_retrieved.holds(path):
            self._add_to_recent(path)
        self._scan_folder(path)
        self._focus_open_file()
        self._show_applicable_tools()

    def _show_no_tags(self, text: str):
        tree = self.tag_tree
        tree.clear()
        item = QTreeWidgetItem([text, "", "", ""])
        item.setForeground(0, tree.palette().mid())
        tree.invisibleRootItem().addChild(item)

    def _show_image(self, prepared: PreparedImage | Exception):
        if isinstance(prepared, Exception):
            raise prepared          # decoding failed on the worker thread
        self.image_panel.show_prepared(prepared)

    def _fill_panel(self, name: str, fill, fallback):
        """Run *fill*; if it raises, log it, run *fallback* and return None."""
        try:
            return fill()
        except Exception as e:
            log.error("The %s could not show this file: %s: %s",
                      name, type(e).__name__, e)
            fallback(e)
            return None

    def _populate_tags(self, ds):
        """Fill the tag tree, and filter it by what the filter field holds.

        The filter outlives the file (redesign step 9), so one tag can be
        followed across a whole folder. A filter still waiting for a pause in
        typing is applied now rather than to the old tree.
        """
        self._filter_timer.stop()
        self._forget_cleared_filter()          # a new file: the notice was about the old
        self.tag_tree.populate(ds)
        if self.filter_box.text().strip():
            self.tag_tree.filter(self.filter_box.text())

    def _show_tree_error(self, error: Exception):
        self.tag_tree.clear()
        item = QTreeWidgetItem([f"Tags could not be shown: {error}", "", "", ""])
        item.setForeground(0, self.tag_tree.palette().mid())
        self.tag_tree.invisibleRootItem().addChild(item)

    def _confirm_discard_if_modified(self, reload: bool = False) -> bool:
        """Prompt to save/discard unsaved edits. Returns False to cancel the switch.

        Discard drops the edits there and then, by closing the file -- or, with
        *reload*, by reading it again for a window that goes on showing it.
        """
        if not self._modified or self._reverting:
            return True
        name = os.path.basename(self.current_file or "") or "This file"
        resp = QMessageBox.question(
            self, "Unsaved Changes",
            f"{unsaved_text(name, self.document.unsaved_steps)}\nSave before switching?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if resp == QMessageBox.StandardButton.Cancel:
            return False
        if resp == QMessageBox.StandardButton.Save:
            self.save_file()
            # Abort the switch if the save was cancelled or failed.
            return not self._modified
        # Discard. The edits must not outlive the answer: left in memory, they
        # could still be saved -- from the second prompt Quit raises when Qt
        # closes the window, or with Cmd+S once a window closed on macOS is
        # opened again from the Dock.
        path = self.current_file
        self._close_file()
        log.info("Unsaved edits discarded")
        if reload and path:
            self.load_file(path)
        return True

    def _close_file(self):
        """Return the window to the no-file state it starts in."""
        self.document.close()
        self._show_title()
        self._show_placeholder()
        self.header_strip.load_dataset(None)
        self.image_panel.clear()
        self._sector_panel.clear()
        self._show_sector_tab(False)
        self._update_export_actions()       # nothing left to export
        for action in (self.save_action, self.save_as_action):
            if action is not None:
                action.setEnabled(False)
        self._show_status()
        self._forget_cleared_filter()
        self._mark_findings()
        # A strip narrowed to a series keeps it, with no file ringed (D6).
        scope = self._strip_scope
        self._folder_files = list(scope.files) if scope is not None else []
        self._folder_index = -1
        self._folder_scan = None
        self._update_nav_state()
        self._show_applicable_tools()

    def _on_edit_requested(self, element, tree_item: QTreeWidgetItem):
        # Belt and braces. In a read-only session the tree does not ask for an
        # edit and this is not connected to it; the check is here because the
        # dialog it opens is the first step of a mutation, and a mutation path
        # should not depend on a signal connection being the only thing between
        # it and the user.
        if not editing_enabled():
            log.warning("Edit refused: this session is read-only")
            return

        dlg = TagEditDialog(element, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        new_value = dlg.get_result_value()
        before = snapshot(element)
        set_element_value(element, new_value)
        # The tag and its VR, never the value: this is the line that says a
        # file was altered, and it has to be safe to send with the rest.
        log.info("Edited element %s VR %s", tag_str(element.tag), element.VR)

        # Refresh the Value column in the tree, and with it the search text
        # behind the row, which would otherwise go on matching the old value.
        self.tag_tree.refresh_row(tree_item, element)

        # For SQ, rebuild children so the tree reflects structural changes
        if element.VR == "SQ":
            self.tag_tree.rebuild_sequence(tree_item, element)

        # The edited value may no longer match the active filter (or may now
        # match it), so re-apply the filter against the refreshed row.
        self.tag_tree.reapply_filter()

        if unchanged(element, before):
            return                  # the value as it was: no step, not modified
        origin = SEQUENCE_EDITOR if element.VR == "SQ" else TAGS
        self._mark_modified(self.tag_tree, element,
                            change_for(self._dataset, element, before, origin))

    def _mark_modified(self, source=None, element=None, change=None):
        """Record an edit made by *source* to *element*, a step on the
        history if *change* says what it was; every view follows it."""
        self.document.mark_edited(source, element, change)

    def _show_sector_tab(self, shown: bool):
        """Sector Analysis is a tab only while the file has Topcon Maestro's
        sector data (SRS-082); without it, the Image tab is the one shown."""
        tabs = self._right_tabs
        tabs.setTabVisible(1, shown)
        if not shown and tabs.currentIndex() == 1:
            tabs.setCurrentIndex(0)

    def _on_document_edited(self, source, element):
        """Bring every view but the one that made the edit up to date."""
        # An edit may have changed one of the summarised elements, and a stale
        # patient name on screen is exactly the error the strip exists to catch.
        # The findings describe the dataset as edited (AC-046-15).
        if self._dataset is not None:
            self.document.validation = _validated(self._dataset, self.document.validation)
        self.header_strip.load_dataset(self._dataset)
        self._show_title()
        self.modality_label.setText(_modality(self._dataset))
        if source is not self.tag_tree and element is not None:
            self.tag_tree.refresh_element(element)
        # An edit can add or remove what an export would write (the encapsulated
        # document, say), so what is offered is decided again.
        self._update_export_actions()
        if source is not self._sector_panel:
            # Detected afresh: the edit may have changed the values, or moved
            # the sector item, so the item a wheel click writes to is found
            # again rather than remembered. An edit can add the sector data
            # or take it away, and the tab with it.
            self._show_sector_tab(self._sector_panel.reload())
        # The marks, counts and Problems list follow; the current row is kept.
        self._mark_findings()

    def _show_title(self):
        """Title the window with the open file, marked • while it has unsaved edits."""
        self.active_slot.refresh_header()
        if not self.current_file:
            self.setWindowTitle(self.APP_NAME)
            return
        mark = "• " if self._modified else ""
        self.setWindowTitle(
            f"{mark}{os.path.basename(self.current_file)} — {self.APP_NAME}")

    def _source_of(self, path: str) -> str:
        """Where *path* came from: a local file, or the PACS it was retrieved from."""
        if self.pacs_retrieved.holds(path):
            return f"PACS: {self.pacs_retrieved.source_of(path) or 'unknown server'}"
        return LOCAL_SOURCE

    def _show_status(self):
        """Describe the open file in the status bar: where it came from, path,
        size, top-level tags; and that the viewer is not for diagnosis."""
        if not self.current_file:
            self.source_label.setText("")
            self.status_label.setText("")
            self.modality_label.setText("")
            self.notice_label.hide()
            return
        self.source_label.setText(self.document.source)
        self.notice_label.setVisible(bool(INTENDED_USE_NOTICE))
        try:
            file_size = f"{os.path.getsize(self.current_file):,} bytes"
        except OSError:
            file_size = "size unknown"
        # Short of room, only the path is cut: the size and count stay whole.
        if self._dataset is None:               # an image or a PDF
            self.modality_label.setText("")
            tail = f"   |   {file_size}   |   {self.document.label}"
        else:
            self.modality_label.setText(_modality(self._dataset))
            tail = f"   |   {file_size}   |   {len(self._dataset)} top-level tags"
        self.status_label.setText(self.current_file + tail, keep=tail)

    def save_file(self):
        if self._dataset is None:
            return
        if not self.current_file:
            self.save_file_as()
            return
        if not self._modified:
            return      # nothing to write; do not rewrite the original for no reason
        self._write_dataset(self.current_file)

    def save_file_as(self):
        if self._dataset is None:
            return
        default = self.current_file or ""
        path, _ = QFileDialog.getSaveFileName(
            self, "Save DICOM File As", default,
            "DICOM Files (*.dcm *.dicom);;All Files (*)"
        )
        if path:
            self._write_dataset(path)

    def _write_dataset(self, path: str):
        # The independent half of the gate: this is the one place the
        # application writes a DICOM file, so it asks the session mode itself
        # rather than trusting that the command which reached it was one of the
        # ones the window agreed to build.
        if not editing_enabled():
            log.error("Save refused: this session is read-only")
            return

        # The form load_file records, so a file saved and later reopened is
        # one recent-files entry, not two spellings of the same path (a
        # dialog's C:/a/b.dcm and the resolved C:\a\b.dcm on Windows).
        path = str(Path(path).resolve())
        # A link is written through to the file it names: replacing the link
        # itself would leave a plain copy here and the real file unchanged.
        target = os.path.realpath(path)
        exists = os.path.exists(target)
        # os.replace succeeds on a read-only file whenever its folder is
        # writable, which would override protection someone put there on purpose.
        if exists and not os.access(target, os.W_OK):
            log.error("Save refused: %s is read-only", path_for_log(path))
            QMessageBox.critical(
                self, "Save Failed",
                f"{path} is read-only, so it was not changed.\n"
                "Use Save As to write a copy.")
            return

        # Write to a temp file alongside the target, then atomically replace it, so a
        # failure part-way through encoding can never truncate the original file.
        directory = os.path.dirname(target)
        try:
            fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".dcmsave-", suffix=".tmp")
            os.close(fd)
        except Exception as e:
            log.error("Could not create a temp file beside %s: %s: %s",
                      path_for_log(path), type(e).__name__, e)
            QMessageBox.critical(self, "Save Failed", f"Could not create temp file:\n{e}")
            return

        try:
            self._dataset.save_as(tmp_path)
            # mkstemp creates the temp 0600. An existing file keeps its own mode,
            # and a new one gets the mode any other new file in that folder would.
            mode = os.stat(target).st_mode & 0o7777 if exists else _new_file_mode()
            try:
                os.chmod(tmp_path, mode)
            except OSError:
                pass        # e.g. a network share that does not support chmod
            os.replace(tmp_path, target)
        except Exception as e:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            log.error("Could not save %s: %s: %s",
                      path_for_log(path), type(e).__name__, e)
            QMessageBox.critical(self, "Save Failed", f"Could not save file:\n{e}")
            return

        self.current_file = path
        self.document.mark_saved()          # the history's marker moves here (D7)
        # The report describes the file as it now is, where it now is.
        self._dataset_context = describe_dataset(self._dataset, path)
        log.info("Saved %s (%d top-level elements)",
                 path_for_log(path), len(self._dataset))
        self._show_title()
        self._show_status()
        self._add_to_recent(path)
        # Into another folder or as a new file beside the old one, the sibling
        # list has changed; _scan_folder reads it again only if it has.
        self._scan_folder(path)


def _modality(ds) -> str:
    """The dataset's Modality, or nothing if it has none it can give."""
    try:
        return str(ds.get("Modality", "") or "").strip()
    except Exception:
        # Lenient reading lets an undecodable value through; the status bar
        # says nothing rather than fail the load over it.
        return ""
