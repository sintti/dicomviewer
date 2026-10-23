"""The design system's line icons, drawn in the colour of the theme in force.

Each icon is one SVG path on a 16 x 16 grid with a 1.3px round stroke, copied
by name from the design system's ``components/bundle.js``. They are drawn for
this application, not taken from VS Code's Codicons. Only the icons a step of
the plan has used are here; each later step adds its own.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "sun": "M8 5a3 3 0 1 0 0 6a3 3 0 0 0 0-6zM8 1v2M8 13v2M1 8h2M13 8h2"
           "M3 3l1.4 1.4M11.6 11.6L13 13M3 13l1.4-1.4M11.6 4.4L13 3",
    "moon": "M13.5 9.5A5.5 5.5 0 1 1 6.5 2.5a4.5 4.5 0 0 0 7 7z",
    "alert": "M8 2l6.5 11.5h-13zM8 6.5v3M8 11.5v.5",
    "chevrons-right": "M3 3l5 5l-5 5M8 3l5 5l-5 5",
    "chevrons-left": "M13 3l-5 5l5 5M8 3l-5 5l5 5",
    "panel-tags": "M2 2.5h12v11H2zM9.5 2.5v11",
    "panel-explorer": "M2 2.5h12v11H2zM6 2.5v11",
    "files": "M4.5 1.5h4.5l3 3v7h-7.5zM9 1.5v3h3M2.5 4v10h7",
    "folder": "M1.5 3.5h4l1.5 1.5h7.5v7.5h-13z",
    "file": "M4 1.5h5.5l3 3v10h-8.5zM9.5 1.5v3h3",
    "refresh": "M3 8a5 5 0 0 1 9-3M12.5 2v3h-3M13 8a5 5 0 0 1-9 3M3.5 14v-3h3",
    "chevron-right": "M6 3l5 5l-5 5",
    "chevron-down": "M3 6l5 5l5-5",
    "check": "M3 8.5l3 3l7-7",
    "db": "M2.5 4c0-1.1 2.5-2 5.5-2s5.5.9 5.5 2s-2.5 2-5.5 2s-5.5-.9-5.5-2zM2.5 4v4c0 "
          "1.1 2.5 2 5.5 2s5.5-.9 5.5-2V4M2.5 8v4c0 1.1 2.5 2 5.5 2s5.5-.9 5.5-2V8",
    "panel-tools": "M2 2.5h12v11H2zM11.5 2.5v11",
    "panel-tools-left": "M2 2.5h12v11H2zM4.5 2.5v11",
    "layout-1": "M2.5 2.5h11v11h-11z",
    "layout-2": "M2.5 2.5h11v11h-11zM8 2.5v11",
    "layout-4": "M2.5 2.5h11v11h-11zM8 2.5v11M2.5 8h11",
    "layout-preset": "M2.5 2.5h6M2.5 2.5v11h11v-5M8 2.5v11M2.5 8h11M10.5 1.5h3.5v5l-1.75-1.25"
    "l-1.75 1.25z",
    "layout-1-2": "M2.5 2.5h11v11h-11zM9.5 2.5v11M9.5 8h4",
    "window-level": "M8 2a6 6 0 1 0 0 12A6 6 0 0 0 8 2zM8 2v12M8 5h2.5M8 8h3M8 11h2.5",
    "zoom": "M7 2.5a4.5 4.5 0 1 0 0 9a4.5 4.5 0 0 0 0-9zM10.5 10.5l3.5 3.5M5 7h4M7 5v4",
    "pan": "M8 1.5v13M1.5 8h13M8 1.5l-2 2M8 1.5l2 2M8 14.5l-2-2M8 14.5l2-2"
           "M1.5 8l2-2M1.5 8l2 2M14.5 8l-2-2M14.5 8l-2 2",
    "stack": "M8 2l6 3l-6 3l-6-3zM2 8l6 3l6-3M2 11l6 3l6-3",
    "rotate": "M13 8a5 5 0 1 1-1.5-3.5M13 2.5v3h-3",
    "flip": "M8 2v12M5 4L2 8l3 4zM11 4l3 4l-3 4z",
    "invert": "M3 3h10v10H3zM3 3l10 10",
    "reset": "M3 8a5 5 0 1 0 1.5-3.5M3 2.5v3h3",
    # The bottom panel and its Problems tab (D1). The warning sign is "alert".
    "error": "M8 1.5a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13zM5.5 5.5l5 5M10.5 5.5l-5 5",
    "panel-bottom": "M2 2.5h12v11H2zM2 10h12",
    "close": "M4 4l8 8M12 4l-8 8",
    "chevron-up": "M3 10l5-5l5 5",
    # The settings dialog (D2).
    "gear": "M12.59 6.99L14.25 7.19L14.25 8.81L12.59 9.01L11.96 10.53L12.99 11.84L11.84 12.99L10.53 11.96L9.01 12.59L8.81 14.25L7.19 14.25L6.99 12.59L5.47 11.96L4.16 12.99L3.01 11.84L4.04 10.53L3.41 9.01L1.75 8.81L1.75 7.19L3.41 6.99L4.04 5.47L3.01 4.16L4.16 3.01L5.47 4.04L6.99 3.41L7.19 1.75L8.81 1.75L9.01 3.41L10.53 4.04L11.84 3.01L12.99 4.16L11.96 5.47zM8 5.8a2.2 2.2 0 1 0 0 4.4a2.2 2.2 0 0 0 0-4.4z",
    "lock": "M4 7.5h8v6.5H4zM5.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5",
    # The explorer's two views (D6): its folders, and its studies by patient.
    "folders": "M1.5 5h3.5l1.5 1.5h6v6.5h-11zM4 2.5h3.5l1.5 1.5h5.5v6.5",
    "list-tree": "M2.5 2.5h5M4 2.5v10.5h3.5M4 8h3.5M10 8h4M10 13h4M10 2.5h4",
}


def svg(name: str, color: str, stroke: float = 1.3) -> str:
    """The SVG source of icon *name*, stroked in *color*."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" '
        f'viewBox="0 0 16 16" fill="none" stroke="{color}" '
        f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="{PATHS[name]}"/></svg>'
    )


def icon(name: str, color: str, size: int = 16) -> QIcon:
    """Icon *name* as a QIcon, drawn sharp at 1x and 2x."""
    renderer = QSvgRenderer(QByteArray(svg(name, color).encode()))
    result = QIcon()
    for scale in (1, 2):
        pixmap = QPixmap(size * scale, size * scale)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
        painter.end()
        pixmap.setDevicePixelRatio(scale)
        result.addPixmap(pixmap)
    return result
