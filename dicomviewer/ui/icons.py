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
    "layout-1": "M2.5 2.5h11v11h-11z",
    "layout-2": "M2.5 2.5h11v11h-11zM8 2.5v11",
    "layout-4": "M2.5 2.5h11v11h-11zM8 2.5v11M2.5 8h11",
    "layout-1-2": "M2.5 2.5h11v11h-11zM9.5 2.5v11M9.5 8h4",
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
