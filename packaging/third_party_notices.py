"""Write THIRD_PARTY_NOTICES.txt: the licence of every library the installers bundle.

Run by the PyInstaller spec and by setup.py (py2app) while they build, so the
notices always describe the versions actually bundled, and on its own:

    python packaging/third_party_notices.py build/THIRD_PARTY_NOTICES.txt

The libraries are requirements.txt's runtime packages and what they in turn
require, read from the installed distributions. Each entry carries the
package's licence expression, its project page and the full text of every
licence file it ships. PySide6 and shiboken6 ship none, so the GNU LGPL v3
(and the GPL v3 it builds on) are added from packaging/licenses/, with the
LGPL's statement that Qt may be replaced and where its source is.

After the libraries come the data files the application bundles, each with
its licence: DCMTK's private tag dictionary (BUNDLED_DATA).

The file opens with the application's own NOTICE (Apache-2.0 asks that it
travel with every copy); LICENSE and NOTICE are bundled beside it as well.
"""

from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
REQUIREMENTS = REPO_ROOT / "requirements.txt"
NOTICE = REPO_ROOT / "NOTICE"

#: Distributions under the LGPL that ship no licence file of their own.
_QT_DISTRIBUTIONS = {"pyside6-essentials", "pyside6", "shiboken6"}

_QT_STATEMENT = """\
Qt and Qt for Python (PySide6, shiboken6) are used under the GNU Lesser
General Public License version 3, reproduced below together with the GNU
General Public License version 3 that it supplements. They are included as
separate shared libraries, unmodified; you may replace them with your own
build of the same version. Their source code is available from the Qt
Project: https://code.qt.io/cgit/qt/ (Qt) and
https://code.qt.io/cgit/pyside/pyside-setup.git/ (Qt for Python).
"""

_LICENCE_FILE = re.compile(r"(^|/)(licen[cs]es?|copying|notice)([./_-]|$)", re.I)


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _names(requirement: str) -> str | None:
    """The distribution name a requirement line names, or None if it is not one."""
    line = requirement.split("#", 1)[0].strip()
    if not line or line.startswith("-"):
        return None
    match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line)
    return match.group(0) if match else None


def _required(dist: metadata.Distribution) -> list[str]:
    """What *dist* requires at run time: not its extras, whatever the platform."""
    names = []
    for requirement in dist.requires or []:
        if "extra ==" in requirement:
            continue
        name = _names(requirement)
        if name:
            names.append(name)
    return names


def bundled_distributions(requirements: Path = REQUIREMENTS) -> list[metadata.Distribution]:
    """requirements.txt's packages and everything they require, as installed."""
    pending = [n for n in map(_names, requirements.read_text().splitlines()) if n]
    found: dict[str, metadata.Distribution] = {}
    while pending:
        name = pending.pop()
        key = _normalise(name)
        if key in found:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue                    # a requirement for another platform
        found[key] = dist
        pending.extend(_required(dist))
    return sorted(found.values(), key=lambda d: _normalise(d.metadata["Name"]))


def _licence_texts(dist: metadata.Distribution) -> list[tuple[str, str]]:
    texts = []
    for file in dist.files or []:
        if ".dist-info/" in str(file) and _LICENCE_FILE.search(str(file)):
            try:
                raw = Path(file.locate()).read_bytes()
                texts.append((str(file), raw.decode("utf-8", errors="replace")))
            except OSError:
                continue
    return texts


def _project_url(dist: metadata.Distribution) -> str:
    for entry in dist.metadata.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        if label.strip().lower() in ("homepage", "home", "source", "repository"):
            return url.strip()
    return dist.metadata.get("Home-page") or ""


def notices_text(requirements: Path = REQUIREMENTS) -> str:
    rule = "=" * 78
    parts = [
        NOTICE.read_text(encoding="utf-8").rstrip(),
        "",
        "THIRD-PARTY NOTICES",
        "",
        "DICOM Viewer bundles the libraries below. Each is distributed under its",
        "own licence, whose text follows its entry.",
        "",
    ]
    qt_added = False
    for dist in bundled_distributions(requirements):
        name = dist.metadata["Name"]
        licence = dist.metadata.get("License-Expression") or ""
        if not licence:
            # Older metadata puts a whole licence text in License; its first
            # line is the name, and the text itself follows below anyway.
            raw = (dist.metadata.get("License") or "").strip()
            licence = raw.splitlines()[0] if raw else "see below"
        parts += [rule, f"{name} {dist.version}", f"Licence: {licence}"]
        url = _project_url(dist)
        if url:
            parts.append(f"Project: {url}")
        parts.append(rule)
        texts = _licence_texts(dist)
        if _normalise(name) in _QT_DISTRIBUTIONS:
            parts += ["", _QT_STATEMENT.rstrip()]
            if not qt_added:
                for file in ("LGPL-3.0.txt", "GPL-3.0.txt"):
                    parts += ["", (HERE / "licenses" / file).read_text(encoding="utf-8")]
                qt_added = True
            else:
                parts += ["", "(The GNU LGPL v3 and GPL v3 texts appear above, under PySide6.)"]
        for path, text in texts:
            parts += ["", f"--- {path} ---", "", text.rstrip()]
        parts.append("")
    for name, licence in BUNDLED_DATA:
        parts += [rule, name, "Licence: BSD-3-Clause (OFFIS e.V.)", rule, "",
                  licence.read_text(encoding="utf-8").rstrip(), ""]
    return "\n".join(parts) + "\n"


#: Data files bundled inside the application package, each with its licence.
BUNDLED_DATA = [
    ("DCMTK private tag dictionary (private.dic)",
     REPO_ROOT / "dicomviewer" / "data" / "dcmtk" / "COPYRIGHT"),
]


def write_notices(output, requirements: Path = REQUIREMENTS) -> Path:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(notices_text(requirements), encoding="utf-8")
    return output


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else REPO_ROOT / "build" / "THIRD_PARTY_NOTICES.txt"
    print(write_notices(target))
