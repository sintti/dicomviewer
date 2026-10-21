"""Whether this session may change a file: resolved once, in one place.

This viewer is a file-level inspector. Editing began as a verification aid for
one work project, not as something the general user needs, and the threat it
has to answer for is *accident* rather than adversary -- anyone who wants to
alter a DICOM file can do it in three lines of pydicom. So the gate is a
setting -- the File menu's *Enable Editing*, remembered between sessions, or an
environment variable -- not a licence, a build split or an obfuscated check.
Off unless one of them says otherwise, which also states what the product is:
an inspector, with editing as the exception.

**Resolved at start-up, switched only by the window.** The environment is read
once: a variable flipped mid-session must not change the mode under a window
that was built for the other one. The menu is the one way to change it later,
and it goes through the window, which rebuilds what the mode decides -- the
Save commands, the edit gestures -- in the same step as it calls
:func:`set_editing_mode`.

**One resolver.** Feature idea 6 (monetisation) is specified to reuse this seam
rather than add a second gate: a licence check would resolve first, the
environment variable second, the remembered menu choice third, off last, and
:attr:`EditingMode.source` is what records which of them granted it. That is
why the resolution returns a mode object rather than a bare boolean.

Import cost is stdlib-only, as in :mod:`dicomviewer.version`: this module is
read by :mod:`dicomviewer.diagnostics`, which exists to report failures of the
libraries it must therefore not import.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dicomviewer.core.flags import FALSY, TRUTHY

#: Grants editing for the session. Truthy values only; see :func:`resolve_editing`.
EDITING_ENV = "DICOMVIEWER_EDITING"



@dataclass(frozen=True)
class EditingMode:
    """The resolved session mode, and what decided it.

    Frozen because the window exposes it for the life of the session: a mode
    that could be reassigned is a mode that can disagree with the menus built
    from it.
    """

    enabled: bool
    #: What decided the mode -- ``"environment"`` when the variable was read as
    #: an answer, ``"settings"`` when the remembered menu choice was,
    #: ``"menu"`` once the user has switched it in this session, ``"default"``
    #: when nothing did. Feature idea 6 adds ``"licence"`` here without
    #: changing anything that reads the mode.
    source: str
    #: The value that was neither on nor off, kept so the caller can say so.
    unrecognised: str | None = None

    @property
    def label(self) -> str:
        """How the mode names itself to the user, in the status bar and reports."""
        return "Editing enabled" if self.enabled else "Read-only"


def resolve_editing(raw, stored: bool | None = None) -> EditingMode:
    """Read an editing setting; unrecognised values are off, and say so.

    *raw* is the environment variable, *stored* the menu choice remembered from
    an earlier session (``None`` if there is none). The variable, when it says
    on or off, outranks the remembered choice: someone who set it for this
    launch meant this launch.

    Unset and empty mean "not saying" and are not complaints -- the remembered
    choice decides, or off, and a user who set nothing asked for nothing. A
    value that is neither on nor off is a different case: someone tried to
    enable editing and did not, and silence would leave them looking for a
    menu entry that was never built.
    """
    text = "" if raw is None else str(raw).strip()
    if not text:
        if stored is not None:
            return EditingMode(enabled=bool(stored), source="settings")
        return EditingMode(enabled=False, source="default")
    if text.lower() in TRUTHY:
        return EditingMode(enabled=True, source="environment")
    if text.lower() in FALSY:
        return EditingMode(enabled=False, source="environment")
    return EditingMode(enabled=False, source="default", unrecognised=text)


_mode: EditingMode | None = None


_env_read = False
_env_value: str | None = None


def session_environment() -> str | None:
    """The editing variable as this session read it: once, at its first use.

    A window built later in the session -- a second one, or one rebuilt --
    resolves from the same reading, so a variable changed mid-session cannot
    give it a different mode from the first.
    """
    global _env_read, _env_value
    if not _env_read:
        _env_value = os.environ.get(EDITING_ENV)
        _env_read = True
    return _env_value


def editing_mode() -> EditingMode:
    """The session's mode: as the window last set it, or else the environment's.

    The window sets it as it is built, once it has the remembered menu choice
    to hand; until then -- and in a process with no window -- the environment
    alone decides.
    """
    global _mode
    if _mode is None:
        # Feature idea 6's resolver order -- licence, then environment, then
        # the remembered choice, then off -- would begin here, ahead of the
        # variable.
        _mode = resolve_editing(session_environment())
    return _mode


def set_editing_mode(mode: EditingMode) -> EditingMode:
    """Make *mode* the session's mode, and return it.

    Only the window calls this, as it is built and when the menu switches the
    mode, because only the window can rebuild what the mode decides in the
    same step. Anything else that changed it would leave menus that disagree
    with the answer the mutation paths get.
    """
    global _mode
    _mode = mode
    return mode


def editing_enabled() -> bool:
    """Whether this session may change a file."""
    return editing_mode().enabled


def reset_editing_mode() -> None:
    """Forget the resolved mode so the next call reads the environment again.

    A test seam. Nothing in the application calls it: within a session the
    whole point is that the mode does not change.
    """
    global _mode, _env_read
    _mode = None
    _env_read = False
