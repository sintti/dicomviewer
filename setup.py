"""
py2app setup script for DICOM Viewer.

Build commands:
  Development alias build (faster, for testing):
    python setup.py py2app -A

  Full standalone build (for distribution):
    python setup.py py2app

Then copy dist/DicomViewer.app to /Applications.
"""

from setuptools import setup

APP = ["main.py"]
DATA_FILES = ["icon.svg"]

# macOS Info.plist — declares .dcm file association
PLIST = {
    "CFBundleName": "DICOM Viewer",
    "CFBundleDisplayName": "DICOM Viewer",
    "CFBundleIdentifier": "com.dicomviewer.app",
    "CFBundleVersion": "1.0.0",
    "CFBundleShortVersionString": "1.0",
    "NSHumanReadableCopyright": "DICOM Viewer",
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
    "argv_emulation": False,   # Must be False for PyQt6
    "plist": PLIST,
    # "dicomviewer" is the application package that main.py launches.
    "packages": ["dicomviewer", "pydicom", "PyQt6", "fitz", "pymupdf"],
    "iconfile": "icon.icns",
    "optimize": 1,
}

setup(
    name="DICOM Viewer",
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
