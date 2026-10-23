# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for DICOM Viewer — Windows & macOS (non-py2app path).

Usage (run from project root):
    pyinstaller dicomviewer.spec

Output:  dist/DICOM Viewer/   (folder distribution, recommended)
         dist/DICOM Viewer.exe  (if onefile=True below)
"""

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

block_cipher = None

# ── Collect runtime data / binaries for packages that need it ────────────────

pydicom_datas,    pydicom_bins,  pydicom_hidden  = collect_all("pydicom")
# pypdfium2 is the Python binding; pypdfium2_raw carries the PDFium library.
pdfium_datas,     pdfium_bins,   pdfium_hidden   = collect_all("pypdfium2")
pdfraw_datas,     pdfraw_bins,   pdfraw_hidden   = collect_all("pypdfium2_raw")
# keyring finds the platform's credential store through its entry points, so
# its metadata goes too, with every backend module (SRS-062).
keyring_datas,    keyring_bins,  keyring_hidden  = collect_all("keyring")

# The licences of everything bundled, written from the versions installed for
# this build (packaging/third_party_notices.py).
import runpy
_notices = runpy.run_path("packaging/third_party_notices.py")["write_notices"](
    "build/THIRD_PARTY_NOTICES.txt")

all_datas    = pydicom_datas    + pdfium_datas  + pdfraw_datas  + keyring_datas + [
    ("icon.svg", "."), (str(_notices), "."), ("LICENSE", "."), ("NOTICE", "."),
    # The private tag dictionary and its licence, read from beside the
    # package's own modules (dicomviewer/core/private_dict.py).
    ("dicomviewer/data/dcmtk", "dicomviewer/data/dcmtk"),
    # The sector layout definitions (dicomviewer/sectors/layouts.py).
    ("dicomviewer/data/sectors", "dicomviewer/data/sectors"),
]
all_binaries = pydicom_bins     + pdfium_bins   + pdfraw_bins   + keyring_bins
# Hand-maintained additions to what collect_all() finds. Every name here must be
# importable: tests/test_packaging_spec.py asserts it, so an entry that a
# dependency release removes fails the suite instead of degrading to a silent
# "Hidden import not found" line in the build log.
#
# Deliberately absent: "pydicom.encoders" and "pydicom.encoders.native". Both
# were written against pydicom 2.x. In pydicom 3 the package is a deprecation
# shim scheduled for removal in v4.0 and the .native submodule is already gone,
# so PyInstaller reported it as not found on every build. The application does
# not encode pixel data at all; should it ever need to, the replacements are
# "pydicom.pixels.encoders" and "pydicom.pixels.encoders.native".
all_hidden   = pydicom_hidden   + pdfium_hidden + pdfraw_hidden + keyring_hidden + [
    # pydicom pixel-data handlers (loaded dynamically at runtime).
    # Deprecated in pydicom 3 in favour of pydicom.pixels; kept until the app's
    # own import in dicomviewer/compat.py moves, and guarded by the test above.
    "pydicom.pixel_data_handlers",
    "pydicom.pixel_data_handlers.numpy_handler",
    "pydicom.pixel_data_handlers.pillow_handler",
    "pydicom.pixel_data_handlers.util",
    # Qt modules PyInstaller may miss: SVG for the icon, print support for
    # the dialogs, and shiboken6, which PySide6 is bound through.
    "PySide6.QtPrintSupport",
    "PySide6.QtSvg",
    "shiboken6",
]

# ── Analysis ──────────────────────────────────────────────────────────────────

a = Analysis(
    ["main.py"],
    # The repo root, so the dicomviewer package next to main.py is found.
    pathex=["."],
    binaries=all_binaries,
    datas=all_datas,
    hiddenimports=all_hidden,
    hookspath=[],
    hooksconfig={
        # Tell the PySide6 hook to include the platform + style plugins
        "PySide6": {
            "qt_plugins": [
                "platforms",
                "styles",
                "imageformats",
                "iconengines",
            ],
        },
    },
    runtime_hooks=[],
    excludes=[
        # Slim down by excluding test / dev frameworks
        "pytest", "IPython", "matplotlib", "tkinter",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# ── Executable ────────────────────────────────────────────────────────────────

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,    # use COLLECT (folder) — faster startup
    name="DICOM Viewer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,                 # compress binaries; set False if UPX isn't installed
    console=False,            # no terminal window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,         # None = current arch; "x86_64" or "arm64" to cross-compile
    codesign_identity=None,
    entitlements_file=None,
    icon="icon.ico",
)

# ── Collect (folder distribution) ────────────────────────────────────────────

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="DICOM Viewer",
)
