"""Naming and writing rules for exported files. No Qt, no pydicom.

An export writes a file that is not the open one, so none of this is gated by
the session's editing mode. What it must never do is write *over* the open one,
or leave a half-written file where a complete one was expected.
"""

import os
import tempfile


def export_stem(dicom_path: str | None) -> str:
    """The name an export of *dicom_path* is offered under, without extension.

    The DICOM file's own name, because that is the name the user already
    associates with this content. An untitled dataset falls back to "export".
    """
    if not dicom_path:
        return "export"
    stem = os.path.splitext(os.path.basename(dicom_path))[0]
    return stem or "export"


def frame_file_names(stem: str, count: int) -> list[str]:
    """``<stem>_frame001.png`` ... for *count* frames, numbered from one.

    Zero-padded to at least three digits, and to as many as the count needs,
    so that the files sort in frame order everywhere they are listed.
    """
    width = max(3, len(str(count)))
    return [f"{stem}_frame{n:0{width}d}.png" for n in range(1, count + 1)]


def frame_file_name(stem: str, index: int, count: int) -> str:
    """The file name for the single frame *index* (0-based) of *count*.

    A single-frame image exports as ``<stem>.png``; a frame of a multi-frame
    one carries its number, named as :func:`frame_file_names` would name it.
    """
    if count <= 1:
        return f"{stem}.png"
    return frame_file_names(stem, count)[index]


def same_file(a: str | None, b: str | None) -> bool:
    """Whether two paths name the same file, whether or not it exists yet."""
    if not a or not b:
        return False
    try:
        if os.path.exists(a) and os.path.exists(b):
            return os.path.samefile(a, b)
    except OSError:
        pass
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(
        os.path.realpath(b))


def write_bytes_atomically(path: str, data: bytes) -> None:
    """Write *data* to *path* through a temp file beside it, then replace.

    A failure part-way through leaves whatever was at *path* before untouched
    and removes the temp file; it never leaves a truncated export behind. An
    existing target keeps its permissions, as a save does.
    """
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".export-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        if os.path.exists(path):
            try:
                os.chmod(tmp_path, os.stat(path).st_mode & 0o7777)
            except OSError:
                pass
        else:
            # mkstemp creates the file 0600; a new export gets the mode any
            # other new file in that folder would get.
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(tmp_path, 0o666 & ~umask)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
