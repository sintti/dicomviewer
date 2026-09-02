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
fitz_datas,       fitz_bins,     fitz_hidden     = collect_all("fitz")
pymupdf_datas,    pymupdf_bins,  pymupdf_hidden  = collect_all("pymupdf")

all_datas    = pydicom_datas    + fitz_datas    + pymupdf_datas + [("icon.svg", ".")]
all_binaries = pydicom_bins     + fitz_bins     + pymupdf_bins
all_hidden   = pydicom_hidden   + fitz_hidden   + pymupdf_hidden + [
    # pydicom pixel-data handlers (loaded dynamically at runtime)
    "pydicom.pixel_data_handlers",
    "pydicom.pixel_data_handlers.numpy_handler",
    "pydicom.pixel_data_handlers.pillow_handler",
    "pydicom.pixel_data_handlers.util",
    "pydicom.encoders",
    "pydicom.encoders.native",
    # PyQt6 extras that PyInstaller may miss
    "PyQt6.QtPrintSupport",
    "PyQt6.QtSvg",
    "PyQt6.sip",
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
        # Tell the PyQt6 hook to include the platform + style plugins
        "PyQt6": {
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
