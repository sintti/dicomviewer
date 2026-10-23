"""Structured logging, the recent-problems record and the diagnostics report.

The product this belongs to is a file-level inspector used on clinical data, and
that decides the two rules the module is built around.

**A log must be safe to email.** A user who hits a file this viewer cannot read
is going to be asked for the log, and whoever reads it is rarely entitled to the
patient's data. So the log records *what the application did and what went
wrong* in terms of tag numbers, VRs, SOP classes and transfer syntaxes, and
never element values. Filesystem paths are identifiers too -- a clinical export
is routinely named after the patient -- so every path is replaced by a stable
digest before it reaches a handler, whether it came from this application's own
message or from the text of a third-party exception. ``DICOMVIEWER_LOG_PATHS``
turns that substitution off for someone debugging their own machine. A
decoder's exception text keeps its message but loses the values it quotes,
because pydicom names the value it rejected and renders the element a save
failed on, value and all.

**Logging must never be the thing that breaks the viewer.** A log directory that
cannot be created costs the session its log file and nothing else; the in-memory
problem record still fills, the application still starts, and the failure is
itself reported through the record.

Import cost is stdlib-only, as in :mod:`dicomviewer.version`: pydicom is
imported inside :func:`describe_dataset` so that configuring logging cannot
depend on the library whose failures it exists to record.

Verbosity is read from ``DICOMVIEWER_LOG_LEVEL`` for now. Feature idea 1 (a
typed settings store) is where it belongs once that exists; an environment
variable is what the application has today, and it is the same mechanism
:mod:`dicomviewer.editing` uses for the editing gate, down to the treatment of
an unrecognised value: fall back, and say which value was rejected.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import logging.handlers
import os
import re
import secrets
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from dicomviewer.core.flags import is_truthy
from dicomviewer.editing import editing_mode
from dicomviewer.version import APP_NAME, build_environment, diagnostics_text

#: Root of the application's logger tree. Every logger this module hands out
#: sits under it, so one level and one set of handlers govern the whole app.
ROOT_LOGGER = "dicomviewer"

#: Environment variables. All three are destined for feature idea 1's settings
#: store; until then this is where the knobs live.
LOG_LEVEL_ENV = "DICOMVIEWER_LOG_LEVEL"
LOG_PATHS_ENV = "DICOMVIEWER_LOG_PATHS"
LOG_DIR_ENV = "DICOMVIEWER_LOG_DIR"

DEFAULT_LEVEL = logging.INFO
LOG_FILENAME = "dicomviewer.log"

#: One rotation is about a fortnight of ordinary use, and four files bound the
#: log at 4 MB -- small enough to attach to a mail, long enough to still hold
#: the session before the one the user is reporting.
MAX_LOG_BYTES = 1_000_000
LOG_BACKUP_COUNT = 3

#: What the in-app "recent problems" view shows: a warning is the first level at
#: which something has gone wrong for the user rather than merely happened.
PROBLEM_LEVEL = logging.WARNING
RECENT_PROBLEMS_LIMIT = 200

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "warn": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}

# Where a path starts: a drive, a UNC share, the root or the home directory.
_PATH_START = r"""(?:[A-Za-z]:[\\/]|\\\\[^\s\\]+\\|~?/)"""

# A path, as it appears in a message or in an exception's text. It is the
# backstop: the application's own messages log paths through path_for_log, so
# what this has to catch is text nobody here composed. Folders named after a
# patient routinely contain spaces and commas, so neither ends a path:
#
# * quoted, as exception text wraps one, a path runs to its closing quote;
# * unquoted, it runs to the end of its clause -- a line end, a quote, an angle
#   bracket, a pipe or ": " -- which can take the words after it too. Erring
#   that way costs a log some prose; erring the other way costs a name.
#
# The lookbehind keeps "MONOCHROME1/2" and "and/or" out of it: a path starts a
# token, it does not continue one.
_PATH_PATTERN = re.compile(
    rf"""(?<=(?P<q>['"])){_PATH_START}(?:(?!(?P=q))[^\n])*(?=(?P=q))"""
    rf"""|(?<![\w.~]){_PATH_START}[^\s'"<>|]"""
    r"""(?:(?!:\s)[^\n\t'"<>|])*?"""
    r"""(?=[\s.,;:)\]]*(?:$|[\n\t'"<>|]|:\s))""",
    re.MULTILINE,
)
_STARTS_WITH_PATH = re.compile(_PATH_START)

#: What a value scrubbed out of exception text is replaced by.
VALUE_PLACEHOLDER = "<value>"

# pydicom's rendering of a whole element in its exception text, e.g.
# "(0010,0010) Patient's Name   PN: 'DOE^JANE'": everything after the VR goes.
_ELEMENT_LINE = re.compile(
    r"^(\s*\([0-9A-Fa-f]{4},[0-9A-Fa-f]{4}\) .*?\b[A-Z]{2}: ).+$", re.MULTILINE)

# A quoted literal, e.g. the '1,5' of "Invalid value for VR DS: '1,5'", with
# the b'' of a bytes value. A quote inside a word ("can't") does not open one.
_QUOTED = re.compile(
    r"""(?<!\w)[bBrRuU]{0,2}(?P<q>['"])(?P<body>(?:(?!(?P=q))[^\n])*)(?P=q)(?!\w)""")


# ── Redaction ────────────────────────────────────────────────────────────────

def environment_decides(name: str) -> bool:
    """Whether environment variable *name* is set, so decides for the session
    over the choice kept in the settings (the settings dialog shows it locked)."""
    return bool(str(os.environ.get(name) or "").strip())


#: The settings' choice of whether paths are logged, for when the
#: environment does not say (set_log_preferences).
_paths_preferred = False


def paths_are_logged() -> bool:
    """Whether this session writes filesystem paths to the log unredacted."""
    if environment_decides(LOG_PATHS_ENV):
        return is_truthy(os.environ.get(LOG_PATHS_ENV))
    return _paths_preferred


def set_log_preferences(detailed: bool | None = None, paths: bool | None = None) -> None:
    """Apply the settings' log detail and path choice, from now on.

    Each gives way to its environment variable when that is set: someone
    who set it for this launch meant this launch.
    """
    global _paths_preferred
    if paths is not None:
        _paths_preferred = bool(paths)
    if detailed is not None and not environment_decides(LOG_LEVEL_ENV):
        level = logging.DEBUG if detailed else DEFAULT_LEVEL
        logging.getLogger(ROOT_LOGGER).setLevel(level)
        if _state is not None:
            _state.level = level


#: Keys the path tokens. Random per process until the application installs
#: the per-install key it keeps in its settings (set_token_key).
_token_key = secrets.token_bytes(32)


def set_token_key(key: bytes) -> None:
    """Key path tokens with *key*, the secret this installation keeps.

    Kept in the application's settings, not beside the log: a log folder sent
    with a bug report must not carry what would reverse its tokens.
    """
    global _token_key
    _token_key = bytes(key)


def path_token(path) -> str:
    """The stable handle a redacted path is logged as, e.g. ``<path:3f0a91c7>``.

    A digest rather than a placeholder because two lines about the same file
    have to be recognisable as such -- "opened, then failed to save" is the
    shape of most reports. Keyed with a secret of this installation's: an
    unkeyed digest let anyone holding a log and a list of likely patient
    names confirm which files had been opened. The tokens stay stable across
    runs on one machine, which is all a report needs.
    """
    digest = hmac.new(_token_key, str(path).encode("utf-8", "replace"),
                      hashlib.sha256).hexdigest()
    return f"<path:{digest[:8]}>"


def path_for_log(path) -> str:
    """*path* as a log line may carry it: its token, or itself when paths are logged.

    What the application's own messages pass instead of a path, so that how
    far a path runs is never left to :func:`redact` to guess.
    """
    return str(path) if paths_are_logged() else path_token(path)


def redact(text: str) -> str:
    """Replace every filesystem path in *text* with its token.

    Applied to the formatted record rather than to the call site's arguments,
    so it covers exception messages and tracebacks -- the places a path arrives
    without anyone here having chosen to put it there.
    """
    if paths_are_logged():
        return text
    return _PATH_PATTERN.sub(lambda m: path_token(m.group(0)), text)


def scrub_values(text: str) -> str:
    """Replace the element values a decoder's message quotes with a placeholder.

    pydicom names the value it rejected, and a save that fails renders the
    whole element, value included -- a patient's name, if that is the element.
    The message around the value is the diagnosis and is kept. A quoted path is
    left for :func:`redact`, which turns it into a token rather than losing it.
    """
    text = _ELEMENT_LINE.sub(lambda m: m.group(1) + VALUE_PLACEHOLDER, text)
    return _QUOTED.sub(
        lambda m: (m.group(0) if _STARTS_WITH_PATH.match(m.group("body"))
                   else VALUE_PLACEHOLDER),
        text)


class RedactingFormatter(logging.Formatter):
    """Formatter that keeps paths and element values out of what it produces.

    Paths are redacted from the whole record. Values are scrubbed from
    exception text only -- an exception passed as an argument, and the message
    lines of a traceback -- because the application's own messages carry none,
    and some of them quote a setting back to the user who supplied it.
    """

    def format(self, record: logging.LogRecord) -> str:
        if isinstance(record.args, tuple) and any(
                isinstance(arg, BaseException) for arg in record.args):
            # A copy, so that other handlers and the caller see the record as made.
            record = logging.makeLogRecord(record.__dict__)
            record.args = tuple(
                scrub_values(str(arg)) if isinstance(arg, BaseException) else arg
                for arg in record.args)
        return redact(super().format(record))

    def formatException(self, ei) -> str:
        # A traceback's frames and source lines are indented; its exception
        # messages start at the margin, and those are what can quote a value.
        return "\n".join(
            scrub_values(line) if line[:1] and not line[0].isspace() else line
            for line in super().formatException(ei).splitlines())


# ── The recent-problems record ───────────────────────────────────────────────

@dataclass(frozen=True)
class Problem:
    """One warning or worse, as the in-app view and the report show it."""

    when: str
    level: str
    source: str
    message: str

    def as_line(self) -> str:
        return f"{self.when}  {self.level:<8} {self.source}: {self.message}"


class RecentProblems(logging.Handler):
    """Keeps the last :data:`RECENT_PROBLEMS_LIMIT` warnings in memory.

    The bound matters: a malformed file can fail per element, and a thousand
    identical warnings must cost bounded memory rather than the session.
    """

    def __init__(self, limit: int = RECENT_PROBLEMS_LIMIT):
        super().__init__(level=PROBLEM_LEVEL)
        self._problems: deque[Problem] = deque(maxlen=limit)

    def emit(self, record: logging.LogRecord):
        try:
            message = self.format(record)
        except Exception:                   # noqa: BLE001 - never break the app
            message = redact(str(record.msg))
        self._problems.append(Problem(
            when=time.strftime(DATE_FORMAT, time.localtime(record.created)),
            level=record.levelname,
            source=record.name,
            message=message,
        ))

    def problems(self) -> list[Problem]:
        """The record, oldest first."""
        return list(self._problems)

    def clear(self):
        self._problems.clear()


# ── Configuration ────────────────────────────────────────────────────────────

@dataclass
class LoggingState:
    """What :func:`configure_logging` built, for the views that report on it."""

    level: int
    log_path: Path | None
    problems: RecentProblems
    handlers: list[logging.Handler] = field(default_factory=list)
    file_error: str | None = None


_state: LoggingState | None = None


def current_state() -> LoggingState | None:
    """The configured logging state, or None when nothing configured it."""
    return _state


def resolve_level(raw) -> tuple[int, str | None]:
    """Read a verbosity setting; returns ``(level, unrecognised_value)``.

    Unset and empty mean the default and are not complaints. Anything else
    unrecognised is reported back so the caller can log it: a user who sets
    ``DICOMVIEWER_LOG_LEVEL=verbose`` and gets silence has been told nothing,
    and the level they expected is exactly what they no longer have.
    """
    if raw is None:
        return DEFAULT_LEVEL, None
    text = str(raw).strip()
    if not text:
        return DEFAULT_LEVEL, None
    if text.lower() in _LEVELS:
        return _LEVELS[text.lower()], None
    if text.isascii() and text.isdigit():      # not "²", which int() refuses
        return int(text), None
    return DEFAULT_LEVEL, text


def log_directory() -> Path:
    """The per-user directory this platform keeps application logs in.

    Each platform has one place its users (and its support staff) already know
    to look, so the log goes there rather than beside the executable -- which on
    macOS is inside a read-only bundle in any case.
    """
    override = os.environ.get(LOG_DIR_ENV)
    if override:
        return Path(override).expanduser()
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Logs" / APP_NAME
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local"
        return Path(base) / APP_NAME / "Logs"
    state = os.environ.get("XDG_STATE_HOME") or home / ".local" / "state"
    return Path(state) / "dicomviewer" / "logs"


def configure_logging(level=None, directory=None, force: bool = False) -> LoggingState:
    """Install the application's handlers. Idempotent unless *force*.

    Called once at start-up. A second call without *force* returns the state
    the first one built rather than doubling every line, which is what a
    module-scope call from a second entry point would otherwise cost.
    """
    global _state
    if _state is not None and not force:
        return _state
    reset_logging()

    raw = level if level is not None else os.environ.get(LOG_LEVEL_ENV)
    resolved, unrecognised = resolve_level(raw)

    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(resolved)
    # The application owns this tree. Propagating would hand every line to
    # whatever the embedding process configured on the root logger, which for a
    # clinical log is a disclosure decision made by accident.
    logger.propagate = False

    problems = RecentProblems()
    problems.setFormatter(RedactingFormatter("%(message)s"))
    handlers: list[logging.Handler] = [problems]

    # A frozen Windows build has no stderr to write to.
    if sys.stderr is not None:
        stream = logging.StreamHandler()
        stream.setFormatter(RedactingFormatter(LOG_FORMAT, DATE_FORMAT))
        handlers.append(stream)

    log_path, file_error = _open_log_file(directory)
    if log_path is not None:
        file_handler = _PrivateRotatingFileHandler(
            log_path, maxBytes=MAX_LOG_BYTES, backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(RedactingFormatter(LOG_FORMAT, DATE_FORMAT))
        handlers.append(file_handler)

    for handler in handlers:
        logger.addHandler(handler)

    _state = LoggingState(level=resolved, log_path=log_path, problems=problems,
                          handlers=handlers, file_error=file_error)

    if unrecognised is not None:
        logger.warning("Unrecognised %s value %r; logging at %s",
                       LOG_LEVEL_ENV, unrecognised,
                       logging.getLevelName(resolved))
    if file_error is not None:
        # Worth a warning rather than silence: the user about to be asked for
        # the log file needs to know there is not going to be one.
        logger.warning("No log file this session: %s", file_error)
    return _state


#: The log names files and records failures; on a shared machine it is for its
#: owner alone. (On Windows the per-user directory already is.)
_PRIVATE_DIR_MODE = 0o700
_PRIVATE_FILE_MODE = 0o600


def _make_private(path: Path, mode: int) -> None:
    try:
        if path.stat().st_mode & 0o777 != mode:
            os.chmod(path, mode)
    except OSError:
        pass        # e.g. a filesystem without POSIX modes


class _PrivateRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """A rotating log whose every file, rotated ones included, is owner-only."""

    def _open(self):
        stream = super()._open()
        _make_private(Path(self.baseFilename), _PRIVATE_FILE_MODE)
        return stream


def _open_log_file(directory=None) -> tuple[Path | None, str | None]:
    """Make sure the log directory exists; returns ``(path, error)``."""
    target = Path(directory) if directory is not None else log_directory()
    try:
        target.mkdir(parents=True, exist_ok=True, mode=_PRIVATE_DIR_MODE)
        _make_private(target, _PRIVATE_DIR_MODE)
        path = target / LOG_FILENAME
        # Opened here rather than left to the handler so that an unwritable
        # location is a reported condition instead of a traceback out of the
        # first log call.
        os.close(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT,
                         _PRIVATE_FILE_MODE))
        _make_private(path, _PRIVATE_FILE_MODE)
        return path, None
    except OSError as error:
        return None, f"{type(error).__name__}: {error}"


def reset_logging():
    """Remove the handlers this module installed. For tests and for *force*."""
    global _state
    logger = logging.getLogger(ROOT_LOGGER)
    if _state is not None:
        for handler in _state.handlers:
            logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:               # noqa: BLE001
                pass
    _state = None


def get_logger(name: str) -> logging.Logger:
    """The logger for a module, always within the application's tree."""
    if name == ROOT_LOGGER or name.startswith(ROOT_LOGGER + "."):
        return logging.getLogger(name)
    return logging.getLogger(f"{ROOT_LOGGER}.{name}")


def recent_problems() -> list[Problem]:
    """Every warning or worse recorded since start-up, oldest first."""
    return _state.problems.problems() if _state is not None else []


def clear_problems():
    """Empty the recent-problems record; the log file keeps its own copy."""
    if _state is not None:
        _state.problems.clear()


def install_excepthook():
    """Log an unhandled exception before the interpreter's own hook sees it.

    Qt does not carry an exception out of a slot: PySide hands it to
    ``sys.excepthook`` and carries on, so without this it reaches stderr at
    most, which a frozen Windows build does not have. Logging it here is the
    difference between a crash report and nothing at all.
    """
    previous = sys.excepthook
    if getattr(previous, "_dicomviewer_hook", False):
        return previous

    def hook(exc_type, exc, traceback):
        if not issubclass(exc_type, KeyboardInterrupt):
            try:
                get_logger("crash").critical(
                    "Unhandled %s", exc_type.__name__,
                    exc_info=(exc_type, exc, traceback))
            except Exception:               # noqa: BLE001 - reporting a crash
                pass                        # must not replace it with another
        previous(exc_type, exc, traceback)

    hook._dicomviewer_hook = True           # type: ignore[attr-defined]
    sys.excepthook = hook
    return hook


# ── Per-file context ─────────────────────────────────────────────────────────

#: The technical attributes a report may name, as ``(label, keyword)``. An
#: allowlist rather than an exclusion list: the question "could this field
#: identify the patient?" is answered once, here, and no element outside this
#: list can reach a log line or the clipboard.
#:
#: Manufacturer and model are in it deliberately. They are what a report about
#: an unreadable file is actually about -- vendors are the reason files are
#: non-conformant -- and the standard's own de-identification profile retains
#: both, while removing the institution and device serial number that would say
#: *where* a study was made.
_TECHNICAL_FIELDS = (
    ("Modality", "Modality"),
    ("Manufacturer", "Manufacturer"),
    ("Model", "ManufacturerModelName"),
    ("Photometric", "PhotometricInterpretation"),
    ("Frames", "NumberOfFrames"),
    ("Rows", "Rows"),
    ("Columns", "Columns"),
    ("Bits Allocated", "BitsAllocated"),
    ("Bits Stored", "BitsStored"),
    ("Samples/Pixel", "SamplesPerPixel"),
)


def _uid_text(uid) -> str:
    """A UID with its registered name, e.g. ``1.2.840…104.1 (Encapsulated PDF…)``."""
    if uid is None:
        return "not present"
    text = str(uid)
    if not text:
        return "not present"
    try:
        from pydicom.uid import UID
        name = UID(text).name
    except Exception:                       # noqa: BLE001 - unregistered/odd UID
        return text
    return text if not name or name == text else f"{text} ({name})"


def describe_dataset(ds, path=None) -> dict[str, str]:
    """The technical identity of one file, as ordered label/value pairs.

    This is the half of a bug report that the About dialog's environment block
    cannot supply: which kind of file, written how, by what. Every field is read
    defensively and independently -- a dataset that raises on one attribute is
    exactly the dataset a report is being written about.
    """
    context: dict[str, str] = {}
    if path is not None:
        context["File"] = path_for_log(path)
        try:
            context["Bytes"] = f"{os.path.getsize(path):,}"
        except OSError:
            pass

    context["SOP Class"] = _uid_text(_safe_attribute(ds, "SOPClassUID"))
    file_meta = _safe_attribute(ds, "file_meta")
    context["Transfer Syntax"] = _uid_text(
        _safe_attribute(file_meta, "TransferSyntaxUID") if file_meta is not None
        else None)

    for label, keyword in _TECHNICAL_FIELDS:
        value = _safe_attribute(ds, keyword)
        if value is not None:
            context[label] = str(value)

    try:
        context["Elements"] = str(len(ds))
    except Exception:                       # noqa: BLE001
        pass
    return context


def _safe_attribute(ds, keyword):
    """``getattr`` that treats a raising attribute as an absent one."""
    if ds is None:
        return None
    try:
        return getattr(ds, keyword, None)
    except Exception:                       # noqa: BLE001 - undecodable element
        return None


def context_text(context: dict[str, str]) -> str:
    """A per-file context as one ``Key: value`` line per field."""
    return "\n".join(f"{key}: {value}" for key, value in context.items())


def context_summary(context: dict[str, str]) -> str:
    """A per-file context on one line, for a single log entry."""
    return " | ".join(f"{key}={value}" for key, value in context.items())


def diagnostics_report(dataset_context: dict[str, str] | None = None,
                       validation: list[str] | None = None) -> str:
    """Everything a bug report needs: environment, open file, recent problems.

    The environment half is :func:`dicomviewer.version.diagnostics_text`
    unchanged, so what About copies stays a subset of what this produces rather
    than a second, divergent answer to the same question.
    """
    sections = [diagnostics_text()]

    # Whether this session could change a file at all, and what decided that.
    # Half the reports about a wrong value turn on it: a read-only session did
    # not write what the reader is looking at.
    mode = editing_mode()
    sections[0] += f"\nMode: {mode.label} (from {mode.source})"

    state = current_state()
    if state is None:
        sections[0] += "\nLog file: none (logging not configured)"
    else:
        # The one path shown in full. It is the application's own file, not the
        # patient's, and the user reading this is being asked to attach it.
        location = state.log_path or f"none this session ({state.file_error})"
        sections[0] += (f"\nLog level: {logging.getLevelName(state.level)}"
                        f"\nLog file: {location}")

    if dataset_context:
        sections.append("Current file:\n" + context_text(dataset_context))
    # Rule IDs, severities and locations only, never a message or a value
    # (SRS-046 AC-046-17): ValidationResult.report_lines makes these.
    if validation is not None:
        sections.append("Validation:\n" + "\n".join(validation))

    problems = recent_problems()
    if problems:
        sections.append(
            f"Recent problems ({len(problems)}):\n"
            + "\n".join(problem.as_line() for problem in problems))
    else:
        sections.append("Recent problems: none recorded.")

    return "\n\n".join(sections)


def environment_line() -> str:
    """The build environment on one line, for the start-up log entry."""
    return "; ".join(f"{key}={value}" for key, value in build_environment().items())
