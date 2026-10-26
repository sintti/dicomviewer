"""
py2app setup script for DICOM Viewer.

Build commands:
  Development alias build (faster, for testing):
    python setup.py py2app -A

  Full standalone build (for distribution):
    python setup.py py2app

Then copy dist/DicomViewer.app to /Applications.
"""

import re
import sys
from pathlib import Path

from setuptools import setup

APP = ["main.py"]
DATA_FILES = ["icon.svg", "LICENSE", "NOTICE"]
if "py2app" in sys.argv:
    # The licences of everything bundled, written from the versions installed
    # for this build. Only when building: the tests run this file for its
    # metadata, and must not write anything.
    import runpy
    DATA_FILES.append(str(runpy.run_path("packaging/third_party_notices.py")["write_notices"](
        "build/THIRD_PARTY_NOTICES.txt")))


def _read_version():
    """The release version, read from ``dicomviewer/version.py`` as text.

    Parsed rather than imported: importing the package would pull in Qt and
    pydicom, which a build machine need not have available at the moment
    setup.py is evaluated.
    """
    source = Path(__file__).parent / "dicomviewer" / "version.py"
    match = re.search(
        r'^__version__\s*=\s*"([^"]+)"$', source.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    if not match:
        raise RuntimeError(f"no __version__ found in {source}")
    return match.group(1)


VERSION = _read_version()

# macOS Info.plist — declares .dcm file association
PLIST = {
    "CFBundleName": "DICOM Viewer",
    "CFBundleDisplayName": "DICOM Viewer",
    "CFBundleIdentifier": "com.dicomviewer.app",
    "CFBundleVersion": VERSION,
    "CFBundleShortVersionString": VERSION,
    "NSHumanReadableCopyright": "Copyright 2026 Erkka Karjalainen",
    "NSHighResolutionCapable": True,
    # File association: .dcm files
    "CFBundleDocumentTypes": [
        {
            "CFBundleTypeName": "DICOM File",
            "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Owner",
            "LSItemContentTypes": [
                "org.dcmtk.dicom-composite-object",
                "public.data",
            ],
            "CFBundleTypeExtensions": ["dcm", "DCM", "dicom", "DICOM"],
            "CFBundleTypeMIMETypes": ["application/dicom"],
        }
    ],
    # Declare the DICOM UTType so macOS recognises it
    "UTImportedTypeDeclarations": [
        {
            "UTTypeIdentifier": "org.dcmtk.dicom-composite-object",
            "UTTypeDescription": "DICOM File",
            "UTTypeConformsTo": ["public.data", "public.item"],
            "UTTypeTagSpecification": {
                "public.filename-extension": ["dcm", "dicom"],
                "public.mime-type": ["application/dicom"],
            },
        }
    ],
}

OPTIONS = {
    "argv_emulation": False,   # Must be False for a Qt application
    "plist": PLIST,
    # "dicomviewer" is the application package that main.py launches.
    # keyring whole: it loads its backends by name.
    "packages": ["dicomviewer", "pydicom", "PySide6", "shiboken6", "pypdfium2", "pypdfium2_raw",
                 "keyring"],
    # keyring's jaraco helpers go as modules, not under "packages": jaraco is a
    # namespace package with no __init__.py, which py2app cannot locate as a
    # package directory ("ImportError: No module named 'jaraco'").
    "includes": ["jaraco.classes.properties", "jaraco.context", "jaraco.functools"],
    "iconfile": "icon.icns",
    "optimize": 1,
}

setup(
    name="DICOM Viewer",
    version=VERSION,
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
