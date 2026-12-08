import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

from nothing_here.desktop.grab import _channel
from nothing_here.domain.strokes import stroke_rows

_APP = QApplication.instance() or QApplication([])


class ChannelTests(unittest.TestCase):
    def test_qimage_bits_become_ints(self) -> None:
        image = QImage(2, 1, QImage.Format.Format_RGB32)
        image.fill(QColor(20, 30, 40))
        raw = image.bits()
        raw.setsize(image.sizeInBytes())
        red = _channel(raw[2])
        green = _channel(raw[1])
        blue = _channel(raw[0])
        self.assertIsInstance(red, int)
        self.assertEqual((red, green, blue), (20, 30, 40))
        rows = stroke_rows([[(red, green, blue), (255, 255, 255)]])
        self.assertEqual(rows, [])
