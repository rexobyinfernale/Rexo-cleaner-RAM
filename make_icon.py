#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Genere app.ico a partir du dessin de ram_cleaner_gui (aucune ressource externe)."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

import ram_cleaner_gui as gui

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(size: int) -> bytes:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    gui.paint_app_icon(painter, size)
    painter.end()

    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def build_ico(path: str) -> None:
    images = [(size, render(size)) for size in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    for size, data in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with open(path, "wb") as fh:
        fh.write(header + entries + b"".join(data for _, data in images))


def main() -> int:
    QGuiApplication(sys.argv[:1])
    build_ico("app.ico")
    print("app.ico genere")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
