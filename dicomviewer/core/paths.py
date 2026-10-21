"""Filesystem naming rules for folder browsing. No Qt, no pydicom."""

import os
import re

# Extensions treated as DICOM for folder browsing. Extension-less files are also
# included, since many scanners write DICOM with no extension. Hidden dotfiles
# are skipped.
DICOM_EXTS = {".dcm", ".dicom"}


def natural_key(name: str):
    """Sort key that orders file2 before file10 (number-aware).

    Splits on runs of ASCII digits; those compare as integers, everything else
    case-folded. ASCII only: str.isdigit is also true of "²" and "①", which
    int() refuses, so a file named "scan²" used to stop the folder listing.
    """
    return [int(t) if t.isascii() and t.isdigit() else t.lower()
            for t in re.split(r"([0-9]+)", name)]


def is_browsable(name: str) -> bool:
    """True if *name* should appear in the folder-browsing sibling list.

    Dotfiles are excluded; extension-less files and the DICOM_EXTS extensions
    (case-insensitive) are included; every other extension is excluded.
    """
    if name.startswith("."):
        return False
    ext = os.path.splitext(name)[1].lower()
    return ext == "" or ext in DICOM_EXTS
