"""Whether this session may change a file: resolved once, in one place.

This viewer is a file-level inspector. Editing began as a verification aid for
one work project, not as something the general user needs, and the threat it
has to answer for is *accident* rather than adversary -- anyone who wants to
alter a DICOM file can do it in three lines of pydicom. So the gate is an
environment variable read at start-up, not a licence, a build split or an
obfuscated check. Off unless the variable says otherwise, which also states
what the product is: an inspector, with editing as the exception.

**Read once.** Re-reading the environment would let the mode change under
windows that were built for the other one -- the Save commands do not exist in
a read-only session, and a variable flipped mid-session would leave a window
that permits an edit it cannot save. The first call resolves it and every
later call returns the same answer.

**One resolver.** Feature idea 6 (monetisation) is specified to reuse this seam
rather than add a second gate: a licence check would resolve first, the
environment variable second, off last, and :attr:`EditingMode.source` is what
records which of them granted it. That is why the resolution returns a mode
object rather than a bare boolean.

Import cost is stdlib-only, as in :mod:`dicomviewer.version`: this module is
read by :mod:`dicomviewer.diagnostics`, which exists to report failures of the
libraries it must therefore not import.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

#: Grants editing for the session. Truthy values only; see :func:`resolve_editing`.
EDITING_ENV = "DICOMVIEWER_EDITING"

#: The same spellings :mod:`dicomviewer.diagnostics` accepts for its own
#: switches, so a user who has set one has not learnt a second convention.
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}


@dataclass(frozen=True)
class EditingMode:
    """The resolved session mode, and what decided it.

    Frozen because the window exposes it for the life of the session: a mode
    that could be reassigned is a mode that can disagree with the menus built
    from it.
    """

    enabled: bool
    #: What decided the mode -- ``"environment"`` when the variable was read as
    #: an answer, ``"default"`` when nothing did. Feature idea 6 adds
    #: ``"licence"`` here without changing anything that reads the mode.
    source: str
    #: The value that was neither on nor off, kept so the caller can say so.
    unrecognised: str | None = None

    @property
    def label(self) -> str:
        """How the mode names itself to the user, in the status bar and reports."""
        return "Editing enabled" if self.enabled else "Read-only"


def resolve_editing(raw) -> EditingMode:
    """Read an editing setting; unrecognised values are off, and say so.

    Unset and empty mean off and are not complaints -- off is the default, and
    a user who set nothing asked for nothing. A value that is neither on nor
    off is a different case: someone tried to enable editing and did not, and
    silence would leave them looking for a menu entry that was never built.
    """
    if raw is None:
        return EditingMode(enabled=False, source="default")
    text = str(raw).strip()
    if not text:
        return EditingMode(enabled=False, source="default")
    if text.lower() in _TRUTHY:
        return EditingMode(enabled=True, source="environment")
    if text.lower() in _FALSY:
        return EditingMode(enabled=False, source="environment")
    return EditingMode(enabled=False, source="default", unrecognised=text)


_mode: EditingMode | None = None


def editing_mode() -> EditingMode:
    """The session's mode, resolved from the environment on first use."""
    global _mode
    if _mode is None:
        # Feature idea 6's resolver order -- licence, then environment, then
        # off -- would begin here, ahead of the variable.
        _mode = resolve_editing(os.environ.get(EDITING_ENV))
    return _mode


def editing_enabled() -> bool:
    """Whether this session may change a file."""
    return editing_mode().enabled


def reset_editing_mode() -> None:
    """Forget the resolved mode so the next call reads the environment again.

    A test seam. Nothing in the application calls it: within a session the
    whole point is that the mode does not change.
    """
    global _mode
    _mode = None
