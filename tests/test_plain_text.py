"""Text from a file is shown as text, never as markup (Unit / Widget).

Qt renders label and tooltip text as HTML when its first line looks like a
tag. Patient names, descriptions, paths and error messages come from the file
or the filesystem, so every widget that shows them must display them
literally: a Patient's Name of ``<b>Doe</b>^John`` reads exactly that.

TC-TXT-01 .. TC-TXT-04.
"""

from __future__ import annotations

import os

import pytest
from pydicom.dataelem import DataElement
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QFormLayout

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.ui.plain_text import might_be_rich_text, plain_label, plain_tooltip
from dicomviewer.ui.problems_dialog import ProblemsDialog
from dicomviewer.ui.tag_edit_dialog import TagEditDialog

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

MARKUP = [
    "<b>Doe</b>^John",
    "<img src='x'>Doe^John",
    "<table><tr><td>Anonymous</td></tr></table>",
    os.path.join(os.sep, "scans", "<i>Doe</i>", "a.dcm"),
    "<b>Doe</b>  ^John\nsecond line",
]


def _as_displayed(tooltip: str) -> str:
    """The text a tooltip shows, decided the way Qt decides it."""
    doc = QTextDocument()
    if might_be_rich_text(tooltip):
        doc.setHtml(tooltip)
    else:
        doc.setPlainText(tooltip)
    return doc.toPlainText().replace("\xa0", " ")


# ── TC-TXT-01 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Doe^John",
    "PatientName (0010,0010)\n<b>Doe</b>^John",
    "3 < 4 and 5 > 2",
    "",
])
def test_TC_TXT_01_tooltip_qt_shows_as_plain_is_unchanged(text):
    """A tooltip that already displays literally keeps its plain layout."""
    assert plain_tooltip(text) == text


# ── TC-TXT-02 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", MARKUP)
def test_TC_TXT_02_markup_in_a_tooltip_is_displayed_literally(text):
    assert might_be_rich_text(text)  # the case under test: Qt would render it
    assert _as_displayed(plain_tooltip(text)) == text


@pytest.mark.parametrize("text", MARKUP)
def test_TC_TXT_02_markup_in_a_plain_label_is_displayed_literally(qtbot, text):
    label = plain_label(text)
    qtbot.addWidget(label)
    assert label.textFormat() == Qt.TextFormat.PlainText
    assert label.text() == text


# ── TC-TXT-03 ────────────────────────────────────────────────────────────────

def test_TC_TXT_03_every_label_showing_file_text_is_plain(qtbot):
    """Patient fields, path, image messages, sector captions, log location
    and the element description: all of them can carry text from outside."""
    app = DicomViewerApp()
    qtbot.addWidget(app)
    sectors = SectorPanel()
    qtbot.addWidget(sectors)
    problems = ProblemsDialog()
    qtbot.addWidget(problems)
    edit = TagEditDialog(DataElement(0x00100010, "PN", "Doe^John"))
    qtbot.addWidget(edit)

    labels = [value for _, value in app.header_strip._cells]
    labels += [app.status_label, app.image_panel._image_label,
               sectors._rnfl_info, sectors._macula_info, problems.log_label]
    for label in labels:
        assert label.textFormat() == Qt.TextFormat.PlainText, label.text()

    # The description is the third row of the edit dialog's header form.
    form = edit.findChild(QFormLayout)
    description = form.itemAt(2, QFormLayout.ItemRole.FieldRole).widget()
    assert description.textFormat() == Qt.TextFormat.PlainText


# ── TC-TXT-04 ────────────────────────────────────────────────────────────────

def test_TC_TXT_04_recent_file_tooltip_shows_the_path_literally(qtbot):
    app = DicomViewerApp()
    qtbot.addWidget(app)
    path = os.path.join(os.sep, "scans", "<b>Doe</b>", "a.dcm")
    app.settings.setValue("recent_files", [path])
    app._update_recent_menu()
    assert _as_displayed(app.recent_menu.actions()[0].toolTip()) == path
