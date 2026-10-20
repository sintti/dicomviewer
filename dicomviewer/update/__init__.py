"""Checking for and installing updates (SRS-044).

Qt-free by design: the release script imports :mod:`dicomviewer.update.manifest`
to build the very manifest the application parses, and neither runs under a
GUI.
"""
