"""Read the packaging metadata the way a build reads it.

``setup.py``'s ``PLIST`` used to be a literal that could be lifted out with
``ast.literal_eval``. It now derives its version from ``dicomviewer.version``,
so the literal parse no longer covers it. Running the module with
``setuptools.setup`` stubbed gives the tests the same dictionary py2app is
handed, without building anything.

``dicomviewer.spec`` cannot be run the same way: it imports PyInstaller, which
is a build-machine dependency the test environment does not carry. It is read
statically instead.
"""

from __future__ import annotations

import ast
import runpy
from pathlib import Path

import setuptools

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = REPO_ROOT / "dicomviewer.spec"


def setup_kwargs(monkeypatch) -> dict:
    """The keyword arguments ``setup.py`` would pass to ``setuptools.setup``."""
    captured: dict = {}
    monkeypatch.setattr(setuptools, "setup", lambda **kwargs: captured.update(kwargs))
    runpy.run_path(str(REPO_ROOT / "setup.py"), run_name="not_main")
    return captured


def bundle_plist(monkeypatch) -> dict:
    """The macOS ``Info.plist`` dictionary ``setup.py`` builds."""
    return setup_kwargs(monkeypatch)["options"]["py2app"]["plist"]


def spec_hidden_imports() -> list[str]:
    """The hand-maintained hidden imports listed in ``dicomviewer.spec``.

    The spec builds ``all_hidden`` by adding a literal list to the results of
    several ``collect_all()`` calls. Only the literal is returned here: the
    ``collect_all()`` half is whatever PyInstaller discovers on the build
    machine, which is not this repository's to assert.
    """
    tree = ast.parse(SPEC_PATH.read_text(encoding="utf-8"), filename=str(SPEC_PATH))

    for node in ast.walk(tree):
        is_all_hidden = (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "all_hidden"
                for target in node.targets
            )
        )
        if not is_all_hidden:
            continue
        return [
            element.value
            for sub in ast.walk(node.value)
            if isinstance(sub, ast.List)
            for element in sub.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        ]

    raise AssertionError(f"no 'all_hidden' assignment found in {SPEC_PATH}")
