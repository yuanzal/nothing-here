import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nothing_here.ui.card_window import CardWindow
from nothing_here.ui.wage_strip import WageStrip

_APP = QApplication.instance() or QApplication([])


class MetricsTests(unittest.TestCase):
    def test_card_uses_one_size_and_can_return_to_the_builtin_sizes(self) -> None:
        card = CardWindow()
        card.apply_metrics(18, "mono")
        self.assertEqual(card._word.font().pixelSize(), 18)
        self.assertEqual(card._phonetic.font().pixelSize(), 18)
        self.assertEqual(card._translation.font().pixelSize(), 18)
        self.assertIn("Consolas", card._word.font().families())
        self.assertEqual(card._phonetic.font().families()[0], "Segoe UI")
        self.assertEqual(card._spell_grid._px, 18)
        card.apply_metrics(None, None)
        self.assertEqual(card._word.font().pixelSize(), 22)
        self.assertEqual(card._spell_grid._px, 16)

    def test_wage_strip_follows_the_category_and_restores(self) -> None:
        strip = WageStrip()
        strip.set_line("CNY￥1")
        strip.apply_metrics(20, "serif")
        self.assertEqual(strip._label.font().pixelSize(), 20)
        self.assertIn("SimSun", strip._label.font().families())
        strip.apply_metrics(None, None)
        self.assertEqual(strip._label.font().pixelSize(), 16)
