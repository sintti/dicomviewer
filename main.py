#!/usr/bin/env python3
"""DICOM Viewer - launcher.

The application itself lives in the ``dicomviewer`` package; this module stays
at the repo root because it is the entry point named by setup.py (py2app) and
dicomviewer.spec (PyInstaller).
"""

from dicomviewer.app.main import main

if __name__ == "__main__":
    main()
