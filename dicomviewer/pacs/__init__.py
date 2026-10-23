"""Reaching a PACS: the servers the user has added, and talking to them.

Redesign steps 17 to 22. The viewer talks DICOMweb straight to the server
(aidocs/design/PACS_ACCESS.md); nothing here touches a widget, so the slow
parts can run off the UI thread.
"""
