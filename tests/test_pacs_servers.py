"""SRS-062 — PACS server settings and the connection test (Unit / Widget / Integration).

TC-PACS-01 .. TC-PACS-07. Isolated QSettings scope (``iso_settings``); the
passwords live in the in-memory credential store of ``memory_keyring``, and
the server is ``fake_dicomweb.FakeDicomWeb`` on localhost.
"""

from __future__ import annotations

import socket
import urllib.request
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox

from dicomviewer.app import pacs as apppacs
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.pacs import servers as servermod
from dicomviewer.pacs.dicomweb import (
    DicomWebClient, DicomWebError, RedirectRefused, _SameOriginRedirects,
)
from dicomviewer.pacs.servers import (
    CREDENTIAL_SERVICE, PacsServer, ServerStore, problem_with,
)
from dicomviewer.ui.pacs import NOT_TESTED, PacsServersDialog
from fake_dicomweb import FakeDicomWeb

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _settle(qtbot):
    qtbot.wait(20)
    QApplication.processEvents()


def _fill(dialog, name, url, user="", password=""):
    for field, text in ((dialog.name, name), (dialog.url, url),
                        (dialog.user, user), (dialog.password, password)):
        field.setText(text)
        field.textEdited.emit(text)


def _save_button(dialog):
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Save)


def _through_dialog(monkeypatch, steps):
    """Make the servers dialog run *steps(dialog)* and then be saved."""
    def run(dialog):
        steps(dialog)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(apppacs.PacsServersDialog, "exec", run)


# ── TC-PACS-01 ───────────────────────────────────────────────────────────────

def test_TC_PACS_01_rail_button_shows_the_pacs_page(qtbot):
    """AC-062-1: the PACS page takes the viewer's place; the explorer steps aside."""
    a = _app(qtbot)
    a.set_explorer_shown(True)
    assert a.pacs_button.accessibleName() == "PACS" and a.pacs_button.toolTip()
    a.pacs_button.click()
    _settle(qtbot)
    assert a.pacs_shown and a.pacs_page.isVisible() and not a.viewer_page.isVisible()
    assert a.pacs_button.isChecked()
    assert not a.explorer.isVisible() and not a.explorer_button.isChecked()
    assert a.pacs_page.picker.text().startswith("No server")
    assert a.pacs_page.add_button.isVisible()
    assert not a.pacs_page.test_button.isVisible()      # nothing to test yet
    assert not a.pacs_page.test_button.isEnabled()

    a.pacs_button.click()                       # pressed again: the viewer
    _settle(qtbot)
    assert not a.pacs_shown and a.viewer_page.isVisible() and a.explorer.isVisible()

    a.set_explorer_shown(False)
    a.pacs_button.click()
    a.explorer_button.click()                   # the explorer goes back to the viewer
    _settle(qtbot)
    assert not a.pacs_shown and a.explorer.isVisible() and not a.pacs_button.isChecked()


# ── TC-PACS-02 ───────────────────────────────────────────────────────────────

def test_TC_PACS_02_fields_and_what_is_wrong_with_them(qtbot):
    """AC-062-2: name, address, user name and password; problems said in place."""
    dialog = PacsServersDialog([], lambda s, p: "Connected")
    qtbot.addWidget(dialog)
    assert [f.accessibleName() for f in (dialog.name, dialog.url, dialog.user, dialog.password)] \
        == ["Name", "Address", "User name", "Password"]
    assert dialog.password.echoMode() == dialog.password.EchoMode.Password
    assert len(dialog.servers) == 1                 # an empty list starts with one

    _fill(dialog, "", "https://pacs.example.org/dicom-web")
    assert dialog.hint.text() == "Give the server a name."
    assert not _save_button(dialog).isEnabled() and not dialog.test_button.isEnabled()
    _fill(dialog, "Hospital", "pacs.example.org")
    assert "must start with https://" in dialog.hint.text()
    _fill(dialog, "Hospital", "https://bob:pw@pacs.example.org/dicom-web")
    assert "own fields" in dialog.hint.text()
    _fill(dialog, "Hospital", "https://pacs.example.org/dicom-web/", "bob", "secret")
    assert dialog.hint.text() == ""
    assert _save_button(dialog).isEnabled() and dialog.test_button.isEnabled()
    assert dialog.server.url == "https://pacs.example.org/dicom-web"   # no trailing /
    _fill(dialog, "Hospital", "http://pacs.example.org/dicom-web", "bob", "secret")
    assert "not encrypted" in dialog.hint.text()
    assert _save_button(dialog).isEnabled()         # a warning, not a refusal
    assert problem_with("X", "ftp://host") is not None


# ── TC-PACS-03 ───────────────────────────────────────────────────────────────

def test_TC_PACS_03_password_kept_in_the_credential_store_only(
        qtbot, monkeypatch, memory_keyring, iso_settings):
    """AC-062-3: the settings keep name, address and user; never the password."""
    a = _app(qtbot)
    a.set_pacs_shown(True)
    _through_dialog(monkeypatch, lambda d: _fill(
        d, "Hospital PACS", "https://pacs.example.org/dicom-web", "bob", "s3cr3t-pw"))
    a.pacs_page.add_button.click()
    server = a.pacs_servers.current()
    assert (server.name, server.url, server.user) == (
        "Hospital PACS", "https://pacs.example.org/dicom-web", "bob")
    assert memory_keyring.passwords == {(CREDENTIAL_SERVICE, server.id): "s3cr3t-pw"}
    a.settings.sync()
    written = "".join(p.read_text(errors="replace")
                      for p in Path(iso_settings).rglob("*") if p.is_file())
    assert "Hospital PACS" in written and "s3cr3t-pw" not in written
    assert a.pacs_page.picker.text().startswith("Hospital PACS · DICOMweb")
    assert not a.pacs_page.add_button.isVisible() and a.pacs_page.test_button.isEnabled()

    # Opened again, the dialog shows the kept password; removing the server
    # removes it from the store too.
    seen = {}

    def remove(dialog):
        seen["password"] = dialog.password.text()
        dialog.remove_server()
    _through_dialog(monkeypatch, remove)
    a.manage_pacs_servers()
    assert seen["password"] == "s3cr3t-pw"
    assert memory_keyring.passwords == {} and a.pacs_servers.servers() == []
    assert a.pacs_page.picker.text().startswith("No server")


# ── TC-PACS-04 ───────────────────────────────────────────────────────────────

def test_TC_PACS_04_test_says_connected_or_why_not(qtbot, monkeypatch):
    """AC-062-4: connected, or a reason a user can act on."""
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY",
                 "all_proxy"):
        monkeypatch.delenv(name, raising=False)     # straight to the server
    with FakeDicomWeb(user="bob", password="right") as fake:
        fake.studies = [{"0020000D": {"vr": "UI", "Value": ["1.2.3"]}}]
        assert DicomWebClient(fake.url, "bob", "right").test() == "Connected"
        path, query, headers = fake.requests[-1]
        assert path == "/dicom-web/studies" and query == {"limit": ["1"]}
        assert headers["Accept"] == "application/dicom+json"

        cases = [
            (DicomWebClient(fake.url, "bob", "wrong"), "user name or password (401)"),
            (DicomWebClient(fake.url.replace("dicom-web", "wado"), "bob", "right"),
             "no DICOMweb service at this address (404)"),
        ]
        for client, reason in cases:
            with pytest.raises(DicomWebError, match=reason.replace("(", r"\(").replace(")", r"\)")):
                client.test()
        fake.fail_with = 403
        with pytest.raises(DicomWebError, match="does not let this user"):
            DicomWebClient(fake.url, "bob", "right").test()
        fake.fail_with = 503
        with pytest.raises(DicomWebError, match="problem of its own"):
            DicomWebClient(fake.url, "bob", "right").test()
        fake.fail_with, fake.html = None, "<html>Sign in</html>"
        with pytest.raises(DicomWebError, match="not with DICOMweb search results"):
            DicomWebClient(fake.url, "bob", "right").test()
        fake.html, fake.delay_s = None, 0.5
        with pytest.raises(DicomWebError, match="did not answer within 0.2 seconds"):
            DicomWebClient(fake.url, "bob", "right", timeout=0.2).test()
        fake.delay_s = 0
        fake.studies = []                       # 204 No Content still connects
        assert DicomWebClient(fake.url, "bob", "right").test() == "Connected"

    with socket.socket() as s:                  # a port nothing listens on
        s.bind(("127.0.0.1", 0))
        closed = s.getsockname()[1]
    with pytest.raises(DicomWebError, match="Nothing answered"):
        DicomWebClient(f"http://127.0.0.1:{closed}/dicom-web").test()
    with pytest.raises(DicomWebError, match="name could not be found"):
        DicomWebClient("https://no-such-host.invalid/dicom-web", timeout=2).test()


# ── TC-PACS-05 ───────────────────────────────────────────────────────────────

def test_TC_PACS_05_dialog_test_button_against_a_server(qtbot):
    """AC-062-4: the dialog tests what is typed, before it is saved."""
    with FakeDicomWeb(user="bob", password="right") as fake:
        dialog = PacsServersDialog(
            [], lambda server, pw: apppacs.connect(dialog, server, pw))
        qtbot.addWidget(dialog)
        assert dialog.result.text() == NOT_TESTED
        _fill(dialog, "Fake", fake.url, "bob", "wrong")
        dialog.test_button.click()
        assert dialog.failed
        assert dialog.result.text() == ("Could not connect. The server did not accept "
                                        "the user name or password (401).")
        _fill(dialog, "Fake", fake.url, "bob", "right")
        assert dialog.result.text() == NOT_TESTED   # an edit asks for a new test
        dialog.test_button.click()
        assert not dialog.failed and dialog.result.text() == "Connected"
        assert not dialog.result_icon.pixmap().isNull()


# ── TC-PACS-06 ───────────────────────────────────────────────────────────────

def test_TC_PACS_06_page_tests_the_server_in_use(qtbot, monkeypatch):
    """AC-062-5: the heading names the server and says how it answered."""
    with FakeDicomWeb(user="bob", password="right") as fake:
        a = _app(qtbot)
        a.set_pacs_shown(True)
        _through_dialog(monkeypatch, lambda d: _fill(d, "Fake", fake.url, "bob", "right"))
        a.manage_pacs_servers()

        def second(dialog):
            dialog.add_server()
            _fill(dialog, "Other", fake.url, "bob", "wrong")
        _through_dialog(monkeypatch, second)
        a.manage_pacs_servers()
        assert a.pacs_servers.current().name == "Other"
        names = [act.text() for act in a.pacs_page.picker.menu().actions() if act.text()]
        assert names == ["Fake · DICOMweb", "Other · DICOMweb", "Manage servers…"]

        a.pacs_page.test_button.click()
        assert a.pacs_page.state.text() == (
            "●  Could not connect. The server did not accept the user name or "
            "password (401).")
        a.pacs_page.picker.menu().actions()[0].trigger()
        assert a.pacs_servers.current().name == "Fake"
        assert a.pacs_page.state.text() == ""           # a new server, untested
        assert a.pacs_page.picker.text().startswith("Fake · DICOMweb")
        a.pacs_page.test_button.click()
        assert a.pacs_page.state.text() == "●  Connected"
        a.close()

        again = _app(qtbot)
        assert again.pacs_servers.current().name == "Fake"


# ── TC-PACS-07 ───────────────────────────────────────────────────────────────

def test_TC_PACS_07_no_credential_store_is_said_plainly(qtbot, monkeypatch):
    """AC-062-3: without a usable store the password is not kept anywhere."""
    import keyring
    from keyring.backends.fail import Keyring as FailKeyring
    keyring.set_keyring(FailKeyring())
    warned = []
    monkeypatch.setattr(apppacs.QMessageBox, "warning",
                        lambda *a, **k: warned.append(a[2]))
    a = _app(qtbot)
    _through_dialog(monkeypatch, lambda d: _fill(
        d, "Hospital", "https://pacs.example.org/dicom-web", "bob", "pw"))
    a.manage_pacs_servers()
    assert warned and "password store could not save" in warned[0]
    assert "The password is not saved." in warned[0]
    assert a.pacs_servers.current().name == "Hospital"      # the rest is kept
    with pytest.raises(servermod.CredentialError):
        servermod.get_password(a.pacs_servers.current().id)
    store = ServerStore(a.settings)
    assert all("pw" != getattr(s, "user") for s in store.servers())
    assert isinstance(store.servers()[0], PacsServer)


# ── TC-PACS-08 ───────────────────────────────────────────────────────────────

def _no_proxy(monkeypatch):
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY",
                 "all_proxy"):
        monkeypatch.delenv(name, raising=False)


def test_TC_PACS_08_login_not_sent_to_another_origin(monkeypatch):
    """AC-062-6: a redirect elsewhere is refused before the login travels."""
    _no_proxy(monkeypatch)
    with FakeDicomWeb(user="bob", password="right") as fake, FakeDicomWeb() as other:
        # Within the server: followed, and the login still works there.
        root = fake.url.replace("/dicom-web", "")
        fake.redirects["/old/studies"] = f"{fake.url}/studies?limit=1"
        assert DicomWebClient(f"{root}/old", "bob", "right").test() == "Connected"
        assert [r[0] for r in fake.requests] == ["/old/studies", "/dicom-web/studies"]

        # Another port, and the same port under another host name: refused.
        for target in (f"{other.url}/studies?limit=1",
                       f"{fake.url.replace('127.0.0.1', 'localhost')}/studies"):
            fake.redirects["/dicom-web/studies"] = target
            with pytest.raises(DicomWebError) as caught:
                DicomWebClient(fake.url, "bob", "right").test()
            assert str(caught.value) == (
                f"The server sent the request on to {target}. The login is not sent "
                f"there; if that is the server, use that address instead.")
        assert other.requests == []
        assert sum(1 for r in fake.requests if r[0] == "/dicom-web/studies") == 3

    # https down to http on the same host and port: refused too.
    handler = _SameOriginRedirects()
    request = urllib.request.Request("https://pacs.example.org/dicom-web/studies",
                                     headers={"Authorization": "Basic Ym9iOnJpZ2h0"})
    with pytest.raises(RedirectRefused):
        handler.redirect_request(request, None, 302, "Found", {},
                                 "http://pacs.example.org:443/dicom-web/studies")
    with pytest.raises(RedirectRefused):
        handler.redirect_request(request, None, 301, "Moved", {},
                                 "http://pacs.example.org/dicom-web/studies")
    followed = handler.redirect_request(request, None, 302, "Found", {},
                                        "https://PACS.example.org:443/dicom-web/v2/studies")
    assert followed.full_url.endswith("/dicom-web/v2/studies")
