"""The PACS servers the user has added, and where their passwords are kept.

A server's name, address and user name are kept in the application settings;
its password goes to the operating system's credential store (the macOS
Keychain, the Windows Credential Manager, the Secret Service on Linux)
through ``keyring``, filed under the server's id. The settings never hold a
password, so the settings file can be read without giving one away.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

from dicomviewer.diagnostics import get_logger

log = get_logger(__name__)

#: Where the server list and the chosen server are remembered.
SERVERS_SETTING = "pacs_servers"
CURRENT_SETTING = "pacs_current"
#: The credential store's name for this application's PACS passwords.
CREDENTIAL_SERVICE = "DICOM Viewer PACS"


class CredentialError(Exception):
    """The credential store could not be used; the message says why, plainly."""


@dataclass
class PacsServer:
    """One server: a name to show, its DICOMweb address and a user name."""

    name: str
    url: str
    user: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def kind(self) -> str:
        """How the viewer talks to it: DICOMweb, for now (PACS_ACCESS.md)."""
        return "DICOMweb"


def normalise_url(text: str) -> str:
    """*text* as a server address: trimmed, without a trailing slash."""
    return text.strip().rstrip("/")


def problem_with(name: str, url: str) -> str | None:
    """What is wrong with a server's name and address, or None if nothing."""
    if not name.strip():
        return "Give the server a name."
    parts = urlsplit(normalise_url(url))
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ("The address must start with https:// (or http://) and name "
                "the server, for example https://pacs.example.org/dicom-web.")
    if parts.username or parts.password:
        return "Put the user name and password in their own fields, not in the address."
    return None


# ── Passwords ────────────────────────────────────────────────────────────────

def _keyring():
    import keyring
    return keyring


def _unusable(action: str, error: Exception) -> CredentialError:
    log.warning("Credential store could not %s: %s: %s", action, type(error).__name__, error)
    return CredentialError(
        f"The system's password store could not {action} the password "
        f"({type(error).__name__}). The password is not saved.")


def get_password(server_id: str) -> str:
    """The password kept for *server_id*, or "" if there is none."""
    try:
        return _keyring().get_password(CREDENTIAL_SERVICE, server_id) or ""
    except Exception as e:      # no backend, locked store, denied access
        raise _unusable("read", e) from e


def set_password(server_id: str, password: str):
    """Keep *password* for *server_id*; an empty one removes what was kept."""
    if not password:
        delete_password(server_id)
        return
    try:
        _keyring().set_password(CREDENTIAL_SERVICE, server_id, password)
    except Exception as e:
        raise _unusable("save", e) from e


def delete_password(server_id: str):
    keyring = _keyring()
    try:
        keyring.delete_password(CREDENTIAL_SERVICE, server_id)
    except keyring.errors.PasswordDeleteError:
        pass                    # there was none
    except Exception as e:
        raise _unusable("remove", e) from e


# ── The list ─────────────────────────────────────────────────────────────────

class ServerStore:
    """The servers in the settings, and which one the PACS page uses."""

    def __init__(self, settings):
        self.settings = settings

    def servers(self) -> list[PacsServer]:
        raw = self.settings.value(SERVERS_SETTING, "", type=str)
        try:
            entries = json.loads(raw) if raw else []
            return [PacsServer(name=str(e["name"]), url=str(e["url"]),
                               user=str(e.get("user", "")), id=str(e["id"]))
                    for e in entries]
        except (ValueError, KeyError, TypeError) as e:
            log.warning("PACS server list unreadable, starting empty: %s: %s",
                        type(e).__name__, e)
            return []

    def save(self, servers: list[PacsServer]):
        self.settings.setValue(SERVERS_SETTING, json.dumps([asdict(s) for s in servers]))
        if self.current() is None:
            self.set_current(servers[0].id if servers else "")

    def current(self) -> PacsServer | None:
        chosen = self.settings.value(CURRENT_SETTING, "", type=str)
        return next((s for s in self.servers() if s.id == chosen), None)

    def set_current(self, server_id: str):
        self.settings.setValue(CURRENT_SETTING, server_id)
