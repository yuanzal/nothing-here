"""抓取屏幕上一块像素。坐标是 Qt 的逻辑像素，返回的图是设备像素。"""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtGui import QGuiApplication, QImage


def grab_logical(x: int, y: int, width: int, height: int) -> tuple[list[list[tuple[int, int, int]]], QRect, float] | None:
    captured = capture_logical(x, y, width, height)
    if captured is None:
        return None
    image, wanted, scale = captured
    return decode_image(image), wanted, scale


def capture_logical(x: int, y: int, width: int, height: int) -> tuple[QImage, QRect, float] | None:
    if width <= 0 or height <= 0:
        return None
    screen = QGuiApplication.screenAt(QPoint(x + width // 2, y + height // 2))
    if screen is None:
        screen = QGuiApplication.primaryScreen()
    if screen is None:
        return None
    geo = screen.geometry()
    wanted = QRect(x, y, width, height).intersected(geo)
    if wanted.isEmpty():
        return None
    pixmap = screen.grabWindow(
        0,
        wanted.x() - geo.x(),
        wanted.y() - geo.y(),
        wanted.width(),
        wanted.height(),
    )
    if pixmap.isNull() or pixmap.width() <= 0 or pixmap.height() <= 0:
        return None
    image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB32)
    scale = image.width() / wanted.width()
    return image, wanted, scale if scale > 0 else 1.0


def decode_image(image: QImage) -> list[list[tuple[int, int, int]]]:
    raw = image.bits()
    raw.setsize(image.height() * image.bytesPerLine())
    stride = image.bytesPerLine()
    pixels: list[list[tuple[int, int, int]]] = []
    for row in range(image.height()):
        start = row * stride
        pixels.append(
            [
                (
                    _channel(raw[start + col * 4 + 2]),
                    _channel(raw[start + col * 4 + 1]),
                    _channel(raw[start + col * 4]),
                )
                for col in range(image.width())
            ]
        )
    return pixels


def _channel(value: int | bytes) -> int:
    # PyQt6 的 QImage.bits() 按下标取出的是长度为 1 的 bytes，不是整数。
    if isinstance(value, int):
        return value
    return value[0]
