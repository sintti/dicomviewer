"""The open file, as one object every view can follow.

Each edit path used to refresh only the views it knew about: a sector edit
left the tag tree showing the old payload, and an edit in the tree left the
wheels showing old values -- and, when it moved the sector item within its
sequence, pointing at the item that had taken its place. Every edit now goes
through :meth:`Document.mark_edited`, and the window brings every other view
up to date from the one signal it emits.

Each edit is also a step on the document's history (D7, SRS-080), a
``QUndoStack``. Unsaved edits are the history away from its saved marker:
undoing back to the marker leaves the file unmodified again.
"""

from datetime import datetime

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from dicomviewer.core.history import Change, apply


class EditCommand(QUndoCommand):
    """One edit on the history: done when made, so pushing it does nothing."""

    def __init__(self, document: "Document", change: Change):
        super().__init__(change.label or change.name)
        self.document = document
        self.change = change
        self._made = True

    def redo(self):
        if self._made:              # the edit was made by the view that asked
            self._made = False
            return
        self.document._step(self.change, undo=False)

    def undo(self):
        self.document._step(self.change, undo=True)


class Document(QObject):
    """The dataset on screen, where it lives, and whether it has unsaved edits."""

    #: After any edit: (the view that made it, or None; the element it changed,
    #: or None). The view that made the edit has already shown it.
    edited = Signal(object, object)
    #: After an undo or a redo: (the change, the element it put back, or None).
    stepped = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.dataset = None
        self.path: str | None = None
        #: The edits, in order; its clean index is the saved marker (D7).
        self.history = QUndoStack(self)
        #: Modified with nothing on the history to say so (set from outside).
        self._forced = False
        #: When the file was last saved in this session, or None.
        self.saved_at: datetime | None = None
        #: The file's technical identity, for the diagnostics report. Empty
        #: until a file is opened, which a report has to describe too.
        self.context: dict[str, str] = {}
        #: Where the file came from, as the slot header and status bar say it:
        #: "Local file", or the PACS server it was retrieved from.
        self.source = ""
        #: "dicom", or "image" or "pdf" for a file with no dataset (step 24),
        #: and what such a file is called ("PNG image").
        self.kind = "dicom"
        self.label = ""
        #: What the SRS-046 rules found in the dataset as it now is, or None
        #: for a file with no dataset (or none open).
        self.validation = None

    def open(self, dataset, path: str, context: dict[str, str], source: str = "",
             kind: str = "dicom", label: str = "", validation=None):
        self.dataset = dataset
        self.validation = validation
        self.path = path
        self.history.clear()        # another file: another history
        self._forced = False
        self.saved_at = None
        self.context = context
        self.source = source
        self.kind, self.label = kind, label

    def close(self):
        self.dataset = None
        self.path = None
        self.history.clear()
        self._forced = False
        self.saved_at = None
        self.context = {}
        self.source = ""
        self.kind, self.label = "dicom", ""
        self.validation = None

    @property
    def modified(self) -> bool:
        """Whether the dataset differs from the file: away from the saved marker."""
        return self._forced or not self.history.isClean()

    @modified.setter
    def modified(self, value: bool):
        """True marks unsaved edits the history does not hold; False, a save:
        the marker moves to where the history is, which it keeps."""
        self._forced = bool(value)
        if not value:
            self.history.setClean()

    def mark_saved(self):
        self.modified = False
        self.saved_at = datetime.now()

    @property
    def unsaved_steps(self) -> int:
        """The steps between the saved marker and where the history is."""
        clean = self.history.cleanIndex()
        index = self.history.index()
        return abs(index - clean) if clean >= 0 else max(index, 1)

    def mark_edited(self, source=None, element=None, change: Change | None = None):
        """An edit was made: on the history if *change* says what it was."""
        if change is not None:
            self.history.push(EditCommand(self, change))
        else:
            self._forced = True
        self.edited.emit(source, element)

    def _step(self, change: Change, undo: bool):
        element = apply(self.dataset, change, undo) if self.dataset is not None else None
        self.stepped.emit(change, element)
