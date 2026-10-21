#!/usr/bin/env python3
"""Rasterize icon.svg into icon.icns (macOS) and icon.ico (Windows).

Run on macOS after editing icon.svg:
    python build_icons.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication
from PIL import Image

ROOT = Path(__file__).resolve().parent
SVG = ROOT / "icon.svg"


def write_png(size: int, dest: Path) -> None:
    renderer = QSvgRenderer(str(SVG))
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()
    img.save(str(dest), "PNG")


def build_icns(tmp: Path, dest: Path) -> None:
    iconset = tmp / "icon.iconset"
    iconset.mkdir(parents=True)
    pairs = [(16, 1), (16, 2), (32, 1), (32, 2),
             (128, 1), (128, 2), (256, 1), (256, 2),
             (512, 1), (512, 2)]
    for base, scale in pairs:
        suffix = "@2x" if scale == 2 else ""
        write_png(base * scale, iconset / f"icon_{base}x{base}{suffix}.png")
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(dest)],
                   check=True)


def build_ico(tmp: Path, dest: Path) -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    largest = tmp / "icon_256.png"
    write_png(256, largest)
    Image.open(largest).convert("RGBA").save(
        str(dest), format="ICO", sizes=[(s, s) for s in sizes])


def main() -> int:
    if not SVG.exists():
        sys.stderr.write(f"missing {SVG}\n")
        return 1
    QApplication.instance() or QApplication([])
    tmp = ROOT / "build" / "icons"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        build_icns(tmp, ROOT / "icon.icns")
        build_ico(tmp, ROOT / "icon.ico")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("wrote icon.icns and icon.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
