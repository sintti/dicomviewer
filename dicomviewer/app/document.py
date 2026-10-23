"""The open file, as one object every view can follow.

Each edit path used to refresh only the views it knew about: a sector edit
left the tag tree showing the old payload, and an edit in the tree left the
wheels showing old values -- and, when it moved the sector item within its
sequence, pointing at the item that had taken its place. Every edit now goes
through :meth:`Document.mark_edited`, and the window brings every other view
up to date from the one signal it emits.
"""

from PySide6.QtCore import QObject, Signal

from dicomviewer.core.raw_bytes import StoredFile


class Document(QObject):
    """The dataset on screen, where it lives, and whether it has unsaved edits."""

    #: After any edit: (the view that made it, or None; the element it changed,
    #: or None). The view that made the edit has already shown it.
    edited = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.dataset = None
        self.path: str | None = None
        self.modified = False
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
        #: The file as it was read, while its elements' offsets still describe
        #: it: None after an edit or a save (the Bytes tab, D3).
        self.stored: StoredFile | None = None

    def open(self, dataset, path: str, context: dict[str, str], source: str = "",
             kind: str = "dicom", label: str = "", validation=None):
        self.dataset = dataset
        self.validation = validation
        self.path = path
        self.modified = False
        self.context = context
        self.source = source
        self.kind, self.label = kind, label
        self.stored = StoredFile.of(path) if dataset is not None and path else None

    def close(self):
        self.dataset = None
        self.path = None
        self.modified = False
        self.context = {}
        self.source = ""
        self.kind, self.label = "dicom", ""
        self.validation = None
        self.stored = None

    def mark_edited(self, source=None, element=None):
        self.modified = True
        self.stored = None
        self.edited.emit(source, element)
