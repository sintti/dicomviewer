"""SRS-063: search a PACS server's studies (redesign step 19).

Every search goes to ``tests/fake_dicomweb.py`` on localhost; the proxy
variables are cleared so it is reached directly.
"""

from __future__ import annotations

from datetime import date

import pytest
from fake_dicomweb import FakeDicomWeb, study
from PySide6.QtCore import Qt

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.pacs.dicomweb import DicomWebError, StudySearch
from dicomviewer.pacs.query import StudyQuery, parse_date_range, study_from_json
from dicomviewer.pacs.servers import PacsServer, set_password
from dicomviewer.ui.pacs import COLUMNS, MODALITIES, NO_MATCH, PROMPT

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch):
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY",
                 "all_proxy"):
        monkeypatch.delenv(name, raising=False)


SAMPLE = [
    study("1.1", "SAMPLE^PATIENT A", "S-000101", "20261020", ("CT",), "CT Chest", "A1", 3, 314),
    study("1.2", "SAMPLE^PATIENT B", "S-000102", "20261019", ("MR",), "MR Brain", "A2", 6, 420),
    study("1.3", "SAMPLE^PATIENT C", "S-000103", "20261014", ("OPT", "OP"), "OCT Macula",
          "A3", 2, 256),
    study("1.4", "OTHER^PERSON", "SAMPLE-9", "20261009", ("CR",), "Chest X-ray", "A4", 2, 2),
    study("1.5", "SAMPLE^PATIENT E", "S-000105", "20261002", ("US",), "Ultrasound", "A5", 1, 48),
]


OCTOBER = "2026-10-01 – 2026-10-31"


def _app(qtbot, fake, user="", password=""):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    server = PacsServer("Fake", fake.url, user)
    a.pacs_servers.save([server])
    a.pacs_servers.set_current(server.id)
    if password:
        set_password(server.id, password)
    a.set_pacs_shown(True)
    return a


def _search(qtbot, a, **fields):
    page = a.pacs_page
    page.patient.setText(fields.get("patient", ""))
    page.accession.setText(fields.get("accession", ""))
    page.modality.setCurrentIndex(max(0, page.modality.findData(fields.get("modality", ""))))
    page.dates.setText(fields.get("dates", ""))
    page.search_button.click()
    qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)


def _rows(page):
    """The studies' rows, group by group (SRS-064)."""
    return [[item.text(c) for c in range(len(COLUMNS))] for item in page.study_items()]


def _searches(fake):
    return [query for path, query, _headers in fake.requests if path == "/dicom-web/studies"]


# ── TC-PSRCH-01 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_01_form_values_become_qido_parameters():
    """AC-063-2: the form's values as QIDO-RS keys; dates read as written."""
    assert parse_date_range("") == (None, None)
    day = date(2026, 10, 1)
    assert parse_date_range("2026-10-01") == (day, day)
    assert parse_date_range("20261001") == (day, day)
    assert parse_date_range("2026-10-01 – 2026-10-22") == (day, date(2026, 10, 22))
    assert parse_date_range("2026-10-01 - 2026-10-22") == (day, date(2026, 10, 22))
    assert parse_date_range("2026-10-01 to 2026-10-22") == (day, date(2026, 10, 22))
    assert parse_date_range("2026-10-01 –") == (day, None)
    assert parse_date_range("– 2026-10-01") == (None, day)
    for wrong in ("yesterday", "2026-13-01", "2026-10-22 – 2026-10-01", "2026-10-01 2026"):
        with pytest.raises(ValueError):
            parse_date_range(wrong)

    q = StudyQuery(patient="smith", accession="A1", modality="CT",
                   first_day=day, last_day=date(2026, 10, 22))
    assert q.patient_keys() == ("PatientName", "PatientID")
    assert q.params("PatientName") == {
        "PatientName": "smith*", "AccessionNumber": "A1", "ModalitiesInStudy": "CT",
        "StudyDate": "20261001-20261022"}
    assert q.params("PatientID")["PatientID"] == "smith"
    assert StudyQuery(patient="SM?TH").params("PatientName") == {"PatientName": "SM?TH"}
    assert StudyQuery(first_day=day, last_day=day).params(None) == {"StudyDate": "20261001"}
    assert StudyQuery(first_day=day).params(None) == {"StudyDate": "20261001-"}
    assert StudyQuery(last_day=day).params(None) == {"StudyDate": "-20261001"}
    assert StudyQuery().patient_keys() == (None,)
    assert StudyQuery().problem() and StudyQuery(modality="CT").problem()
    for enough in (StudyQuery(patient="X"), StudyQuery(accession="A"),
                   StudyQuery(first_day=day), StudyQuery(first_day=day, modality="CT")):
        assert enough.problem() is None
    assert "start date" in StudyQuery(last_day=day).problem()      # nearly unbounded


def test_TC_PSRCH_01b_a_result_read_from_dicom_json():
    """AC-063-3: what a server answers becomes the row and the details."""
    s = study_from_json(study("1.2.3", "DOE^JANE", "P1", "20261020", ("CT", "SR"), "Chest",
                              "ACC9", 3, 120, **{"00080030": ("TM", "093012.5"),
                                                 "00100030": ("DA", "19700101"),
                                                 "00201206": ("IS", "4")}))
    assert (s.uid, s.patient, s.patient_id, s.date, s.time, s.modality, s.description,
            s.accession, s.series, s.images, s.birth_date) == (
        "1.2.3", "DOE^JANE", "P1", "2026-10-20", "09:30", "CT, SR", "Chest", "ACC9", 4, 120,
        "1970-01-01")
    bare = study_from_json({"0020000D": {"vr": "UI", "Value": ["9"]}, "00100010": {"vr": "PN"}})
    assert bare.patient == "" and bare.series is None and bare.modalities == ()
    assert study_from_json({"00100010": {"vr": "PN"}}) is None      # no study UID
    assert study_from_json("nonsense") is None


# ── TC-PSRCH-02 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_02_the_form_matches_the_pacs_board(qtbot):
    """AC-063-1: the design's fields, in its order, with Search and Clear."""
    with FakeDicomWeb() as fake:
        a = _app(qtbot, fake)
        page = a.pacs_page
        assert page.browser.isVisible() and not page.no_server.isVisible()
        assert [f.accessibleName() for f in (page.patient, page.accession, page.modality,
                                             page.dates)] == [
            "Patient name or ID", "Accession number", "Modality", "Study date"]
        xs = [f.mapTo(page, f.rect().topLeft()).x()
              for f in (page.patient, page.accession, page.modality, page.dates,
                        page.search_button, page.clear_button)]
        assert xs == sorted(xs)                     # one row, left to right
        assert [page.modality.itemText(i) for i in range(page.modality.count())] == \
            ["Any", *MODALITIES]
        assert page.search_button.isDefault() and not page.clear_button.isDefault()
        assert [page.results.headerItem().text(c) for c in range(len(COLUMNS))] == [
            "PATIENT", "PATIENT ID", "STUDY DATE", "MOD.", "DESCRIPTION", "SERIES", "IMAGES"]
        assert page.message_text == PROMPT
        assert page.details.isVisible() and page.details.width() == 320
        assert page.detail_meta.text() == "Select a study to see its details."
        assert a.focusWidget() is page.patient

        page.patient.setText("x")
        page.dates.setText("2026-10-01")
        page.modality.setCurrentIndex(2)
        page.clear_button.click()
        assert (page.patient.text(), page.dates.text(), page.modality.currentText()) == \
            ("", "", "Any")


# ── TC-PSRCH-03 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_03_search_by_each_field(qtbot):
    """AC-063-2, AC-063-3: name or ID, accession, modality and dates each narrow it."""
    with FakeDicomWeb(user="bob", password="right") as fake:
        fake.studies = list(SAMPLE)
        a = _app(qtbot, fake, "bob", "right")
        page = a.pacs_page

        _search(qtbot, a, patient="sample")
        # Name from its start, and ID as typed: both found, each once.
        assert [r[1] for r in _rows(page)] == ["S-000101", "S-000102", "S-000103",
                                               "S-000105"]
        _search(qtbot, a, patient="SAMPLE*")
        assert {r[1] for r in _rows(page)} == {"S-000101", "S-000102", "S-000103",
                                               "SAMPLE-9", "S-000105"}
        assert _rows(page)[0] == ["SAMPLE^PATIENT A", "S-000101", "2026-10-20", "CT",
                                  "CT Chest", "3", "314"]
        assert page.state.text() == "●  Connected"
        assert page.count.text() == "5 studies found."
        assert not page.more_button.isVisible()

        _search(qtbot, a, accession="A2")
        assert [r[1] for r in _rows(page)] == ["S-000102"]
        _search(qtbot, a, modality="OP", dates=OCTOBER)
        assert [r[3] for r in _rows(page)] == ["OPT, OP"]
        _search(qtbot, a, dates="2026-10-09 – 2026-10-19")
        assert [r[2] for r in _rows(page)] == ["2026-10-19", "2026-10-14", "2026-10-09"]
        last = _searches(fake)[-1]
        assert last["StudyDate"] == ["20261009-20261019"] and last["limit"] == ["50"]
        assert "StudyDescription" in last["includefield"][0]
        assert all(h.get("Authorization") for p, q, h in fake.requests)

        page.patient.setText("SAMPLE^PATIENT B")
        page.patient.returnPressed.emit()           # Enter searches too
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert [r[1] for r in _rows(page)] == ["S-000102"]


# ── TC-PSRCH-04 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_04_results_load_in_pages(qtbot):
    """AC-063-4: a page at a time, with Load more while the server has more."""
    with FakeDicomWeb() as fake:
        fake.studies = list(SAMPLE)
        a = _app(qtbot, fake)
        a.PACS_PAGE_SIZE = 2
        page = a.pacs_page
        _search(qtbot, a, dates=OCTOBER)
        assert len(_rows(page)) == 2
        assert page.count.text() == "2 studies found. More on the server."
        assert page.more_button.isVisible() and page.more_button.isEnabled()
        page.more_button.click()
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert [r[1] for r in _rows(page)] == ["S-000101", "S-000102", "S-000103",
                                               "SAMPLE-9"]
        assert page.selected.uid == "1.1"           # the selection stays put
        page.more_button.click()
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert len(_rows(page)) == 5 and not page.more_button.isVisible()
        assert page.count.text() == "5 studies found."
        assert [q["offset"][0] for q in _searches(fake)] == ["0", "2", "4"]
        assert not a.load_more_pacs()               # nothing more to ask for

        # Paged on name and ID separately, each with its own offset.
        _search(qtbot, a, patient="SAMPLE")
        while page.more_button.isVisible():
            page.more_button.click()
            qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert sorted(r[1] for r in _rows(page)) == ["S-000101", "S-000102", "S-000103",
                                                     "S-000105"]


def test_TC_PSRCH_04b_a_failed_page_is_asked_for_again():
    """AC-063-4: when one of a page's requests fails, nothing is skipped."""
    class Client:
        def __init__(self):
            self.fail = True
            self.asked = []

        def search_studies(self, params, offset, limit):
            self.asked.append((next(iter(params)), offset))
            if "PatientID" in params and self.fail:
                raise DicomWebError("down")
            return [study(f"{offset + i}", "X") for i in range(limit)]

    client = Client()
    search = StudySearch(client, StudyQuery(patient="X"), page_size=2)
    with pytest.raises(DicomWebError):
        search.next_page()
    client.fail = False
    assert [s.uid for s in search.next_page()] == ["0", "1"]   # the same page
    assert client.asked == [("PatientName", 0), ("PatientID", 0),
                            ("PatientName", 0), ("PatientID", 0)]
    search.next_page()
    assert client.asked[-2:] == [("PatientName", 2), ("PatientID", 2)]


# ── TC-PSRCH-05 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_05_empty_and_error_states(qtbot):
    """AC-063-5: nothing found and a failed search are each said, with a way on."""
    with FakeDicomWeb(user="bob", password="right") as fake:
        fake.studies = list(SAMPLE)
        a = _app(qtbot, fake, "bob", "wrong")
        page = a.pacs_page
        _search(qtbot, a, patient="SAMPLE")
        assert page.message_text == ("Could not search. The server did not accept the "
                                     "user name or password (401).")
        assert page.message_button.isVisible() and page.message_button.text() == "Try again"
        assert page.state.text() == "●  Search failed"

        set_password(a.pacs_servers.current().id, "right")
        page.message_button.click()                 # the same search again
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert len(_rows(page)) == 4 and page.message_text == ""

        _search(qtbot, a, patient="NOBODY")
        assert page.message_text == NO_MATCH and not page.message_button.isVisible()
        assert page.detail_meta.text() == "Select a study to see its details."

        _search(qtbot, a, dates="last week")
        assert page.form_problem.isVisible() and "YYYY-MM-DD" in page.form_problem.text()
        assert page.message_text == NO_MATCH        # no search was made

        # Too wide: nothing, or only a modality, would list the whole PACS.
        sent = len(fake.requests)
        _search(qtbot, a)
        assert page.form_problem.text() == ("Fill in a patient, an accession number or "
                                            "a study date to search.")
        _search(qtbot, a, modality="CT")
        assert page.form_problem.text() == ("Add a patient, an accession number or a "
                                            "study date to search for CT studies.")
        assert len(fake.requests) == sent and page.message_text == NO_MATCH
        _search(qtbot, a, modality="CT", dates=OCTOBER)
        assert not page.form_problem.isVisible() and len(_rows(page)) == 1

        a.PACS_PAGE_SIZE = 2
        _search(qtbot, a, dates=OCTOBER)
        fake.fail_with = 503
        page.more_button.click()
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert len(_rows(page)) == 2                # what was found stays
        assert "Could not load more. The server had a problem of its own (503" \
            in page.count.text()
        assert page.more_button.text() == "Try again"
        fake.fail_with = None
        page.more_button.click()
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert len(_rows(page)) == 4


# ── TC-PSRCH-06 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_06_slow_search_can_be_stopped(qtbot):
    """AC-063-5, AC-063-6: the page stays usable, says the server is slow,
    and a stopped or replaced search's answer is dropped."""
    with FakeDicomWeb() as fake:
        fake.studies = list(SAMPLE)
        fake.delay_s = 0.6
        a = _app(qtbot, fake)
        a.PACS_SLOW_AFTER_MS = 50
        page = a.pacs_page
        page.dates.setText(OCTOBER)
        page.search_button.click()
        assert a.pacs_searching and page.message_text == "Searching Fake…"
        assert page.message_button.text() == "Stop"
        qtbot.waitUntil(lambda: page.message_text.startswith("Still waiting for Fake."),
                        timeout=2000)
        page.patient.setText("typing while it waits")   # the form still takes input
        assert page.patient.text() == "typing while it waits"
        page.message_button.click()                     # Stop
        assert not a.pacs_searching and page.message_text == "Search stopped."
        qtbot.wait(900)                                 # its answer arrives, unused
        assert page.message_text == "Search stopped." and _rows(page) == []

        page.patient.setText("SAMPLE")
        page.search_button.click()                      # slow, then replaced
        fake.delay_s = 0
        _search(qtbot, a, accession="A2")
        qtbot.wait(900)
        assert [r[1] for r in _rows(page)] == ["S-000102"]


def test_TC_PSRCH_06b_stop_then_load_more_skips_nothing(qtbot):
    """AC-063-4, AC-063-6: a stopped page is asked for again, never lost."""
    with FakeDicomWeb() as fake:
        fake.studies = [study(f"2.{i:03}", f"P^{i:03}", f"ID{i:03}", "20261015", ("CT",))
                        for i in range(200)]
        a = _app(qtbot, fake)
        a.PACS_PAGE_SIZE = 50
        page = a.pacs_page
        _search(qtbot, a, dates=OCTOBER)
        assert len(_rows(page)) == 50
        fake.delay_s = 0.5
        page.more_button.click()                        # Load more, then Stop
        assert a.pacs_searching
        a.stop_pacs_search()
        assert page.more_button.isEnabled() and page.more_button.text() == "Load more"
        page.more_button.click()                        # and Load more again
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        qtbot.wait(700)                                 # the stopped answer too
        fake.delay_s = 0
        while page.more_button.isVisible():
            page.more_button.click()
            qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert [r[1] for r in _rows(page)] == [f"ID{i:03}" for i in range(200)]
        assert [q["offset"][0] for q in _searches(fake)] == [
            "0", "50", "50", "100", "150", "200"]


# ── TC-PSRCH-07 ──────────────────────────────────────────────────────────────

def test_TC_PSRCH_07_selecting_a_row_shows_the_study(qtbot):
    """AC-063-3: the selected study's details beside the results."""
    with FakeDicomWeb() as fake:
        fake.studies = [study("1.2.840.1", "DOE^JANE", "P-77", "20261020", ("MR",),
                              "MR Knee", "ACC-5", 4, 96,
                              **{"00080030": ("TM", "141500"), "00100040": ("CS", "F"),
                                 "00080080": ("LO", "Sample Hospital")}),
                        study("1.2.840.2", "DOE^JOHN", "P-78", "20261021", ("CT",), "")]
        a = _app(qtbot, fake)
        page = a.pacs_page
        _search(qtbot, a, patient="DOE")
        assert page.selected.uid == "1.2.840.1"         # the first, chosen for you
        assert page.detail_title.text() == "MR Knee"
        assert page.detail_meta.text() == "DOE^JANE · 2026-10-20 · MR"
        fields = {name: label.text() for name, label in page.detail_fields.items()}
        assert fields["Accession number"] == "ACC-5"
        assert fields["Study date"] == "2026-10-20 14:15"
        assert fields["Sex"] == "F" and fields["Institution"] == "Sample Hospital"
        assert fields["Series"] == "4" and fields["Images"] == "96"
        assert fields["Referring physician"] == "—"
        assert fields["Study UID"] == "1.2.840.1"
        assert page.detail_fields["Study UID"].textInteractionFlags() & \
            Qt.TextInteractionFlag.TextSelectableByMouse

        page.results.setCurrentItem(page.study_items()[1])
        assert page.detail_title.text() == "Study without a description"
        assert page.detail_meta.text() == "DOE^JOHN · 2026-10-21 · CT"

        # Another server: what was found on this one goes.
        other = PacsServer("Other", fake.url)
        a.pacs_servers.save([*a.pacs_servers.servers(), other])
        a.choose_pacs_server(other.id)
        assert _rows(page) == [] and page.message_text == PROMPT
        assert page.detail_meta.text() == "Select a study to see its details."
