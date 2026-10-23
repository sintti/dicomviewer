# SRS-062 — Add a PACS server and test the connection

| Field | Value |
|---|---|
| **ID** | SRS-062 |
| **Category** | PACS |
| **Verification method** | Test |
| **Source** | `dicomviewer/pacs/servers.py`, `dicomviewer/pacs/dicomweb.py`, `dicomviewer/ui/pacs.py`, `dicomviewer/app/pacs.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall let the user add, edit and remove PACS servers, each with a
name, a DICOMweb address, a user name and a password, test whether a server
connects and say why not when it does not, and keep the password in the
operating system's credential store, never in the application settings.

## Rationale

Step 18 of the UI redesign plan ("Server settings and test"), on the path
step 17 recorded (`aidocs/design/PACS_ACCESS.md`): DICOMweb, straight from
the application to the server.

**The PACS page.** The activity rail's second button, the design's `db`
icon, shows the PACS page in place of the viewer; pressed again, or the
Explorer button pressed, the viewer comes back. The explorer closes with the
viewer and returns as it was. The page's heading, on `editor-bg` with a
`border` line under it, says PACS in `ui-title` type, then the server picker
(`field-bg`, "Name · DICOMweb", a menu of the servers and *Manage servers…*),
then the last test's result, and a *Test connection* button. With no server
the page offers *Add a server…*, and *Test connection* is hidden, there
being nothing to test. Search is step 19, SRS-063.

**The servers dialog.** A list of servers with *Add* and *Remove*, and for
the one chosen: Name, Address, User name, Password (hidden as typed). What
is wrong is said under the fields as it is typed: no name, an address that
is not `http(s)://host…`, credentials written into the address; Save and
Test wait until it is right. An `http://` address with a password is
allowed, with a warning that the password would travel unencrypted. *Test
connection* tries what is typed, before it is saved, and says *Connected*
or *Could not connect.* with the reason. *Cancel* keeps nothing.

**The test.** A QIDO-RS search for one study (`GET {address}/studies?limit=1`,
`Accept: application/dicom+json`, HTTP Basic login when a user name is
given), off the UI thread, waiting at most 10 s. 200 with a JSON list and
204 No Content both mean connected. Each failure is put in words a user can
act on: 401 (user name or password), 403 (not allowed), 404 (no DICOMweb
service at this address), 5xx (the server's own problem), an answer that is
not DICOM JSON (for example a sign-in page), a certificate that cannot be
verified, a name that cannot be found, nothing answering on the port, no
answer in time. The system's proxy settings are followed. A redirect is
followed only to the same scheme, host and port: urllib would otherwise send
the login wherever the server points, to another host or from https down to
http. Any other redirect is refused, naming the address the server pointed
to, so the user can enter that address if it is the server. Standard library
only: no HTTP package is added.

**Passwords.** Kept through `keyring` (macOS Keychain, Windows Credential
Manager, Secret Service on Linux) under the service "DICOM Viewer PACS" and
the server's id; removing a server removes its password. The settings keep
the server list as JSON without passwords. If no credential store can be
used, the user is told the password is not saved, and the rest of the
server is.

**New dependency.** `keyring` (MIT) and what it needs (`jaraco.*`,
`more-itertools`, MIT; `pywin32-ctypes`, BSD-3-Clause, on Windows;
`SecretStorage`, BSD-3-Clause, and `jeepney`, MIT, on Linux), locked with
hashes in `requirements-lock.txt`; its licences reach
`THIRD_PARTY_NOTICES.txt` through `packaging/third_party_notices.py`. The
PyInstaller spec collects keyring whole, with its metadata, since it finds
its backends through entry points; py2app takes `keyring` and `jaraco` as
packages.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-062-1 | The activity rail's PACS button shows the PACS page in place of the viewer, and the viewer again; the explorer steps aside and comes back. |
| AC-062-2 | A server has a name, an address, a user name and a password; what is wrong with them is said before Save or Test is allowed. |
| AC-062-3 | The password is kept in the credential store and never in the settings; removing a server removes it; without a store the user is told. |
| AC-062-4 | The test shows Connected, or Could not connect with a reason a user can act on. |
| AC-062-5 | The page names the server in use, lets another be picked, and tests it with its kept password. |
| AC-062-6 | The login is never sent to another origin: a redirect elsewhere is refused and said; one within the server is followed. |

## Traceability

- Verified by `tests/test_pacs_servers.py`, `TC-PACS-01` … `TC-PACS-08`,
  against `tests/fake_dicomweb.py`; `conftest.memory_keyring` keeps every
  test's passwords in memory.
- Implemented by `PacsServer`, `ServerStore` and the password functions in
  `pacs/servers.py`; `DicomWebClient` and `describe` in `pacs/dicomweb.py`;
  `PacsPage` and `PacsServersDialog` in `ui/pacs.py`; `PacsMixin` in
  `app/pacs.py`; and the PACS button and page in `app/window.py`.
