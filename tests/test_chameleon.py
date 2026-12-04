import tempfile
import unittest
from pathlib import Path

from nothing_here.storage.db import AppState, Store
from nothing_here.ui.style import LIGHT, palette_for
from nothing_here.domain.chameleon import (
    MONO,
    SANS,
    SERIF,
    Box,
    FontReport,
    Look,
    classify_font_name,
    clamp_px,
    contrast_ink,
    entry_look,
    families,
    interpret,
    pick_category,
    spell_px,
)


class ClassifyTests(unittest.TestCase):
    def test_maps_reported_names_into_the_three_categories(self) -> None:
        self.assertEqual(classify_font_name("Calibri"), SANS)
        self.assertEqual(classify_font_name("微软雅黑"), SANS)
        self.assertEqual(classify_font_name("宋体"), SERIF)
        self.assertEqual(classify_font_name("Times New Roman"), SERIF)
        self.assertEqual(classify_font_name("Consolas"), MONO)
        self.assertIsNone(classify_font_name("Some Web Font"))

    def test_mono_wins_when_the_name_also_says_sans(self) -> None:
        self.assertEqual(classify_font_name("DejaVu Sans Mono"), MONO)


class MeasureTests(unittest.TestCase):
    def test_clamps_pixel_size(self) -> None:
        self.assertEqual(clamp_px(8), 12)
        self.assertEqual(clamp_px(16), 16)
        self.assertEqual(clamp_px(40), 28)

    def test_spell_cells_stay_at_least_16(self) -> None:
        self.assertEqual(spell_px(12), 16)
        self.assertEqual(spell_px(20), 20)

    def test_contrast_follows_background_brightness(self) -> None:
        self.assertEqual(contrast_ink((250, 250, 250)), "#1C1C1C")
        self.assertEqual(contrast_ink((10, 10, 12)), "#F5F5F5")

    def test_families(self) -> None:
        self.assertEqual(families(SANS), ("Microsoft YaHei", "Microsoft YaHei"))
        self.assertEqual(families(SERIF), ("SimSun", "SimSun"))
        self.assertEqual(families(MONO), ("Consolas", "Microsoft YaHei"))


class PickTests(unittest.TestCase):
    def test_reported_name_counts_only_when_its_box_hits_the_row(self) -> None:
        row = Box(0, 0, 40, 16)
        on_row = FontReport("宋体", Box(4, 0, 20, 16))
        elsewhere = FontReport("宋体", Box(0, 80, 20, 16))
        self.assertEqual(pick_category(row, on_row, None), SERIF)
        self.assertEqual(pick_category(row, elsewhere, {"sans": 0.2, "serif": 0.9}), SERIF)

    def test_close_scores_fall_back_to_yahei(self) -> None:
        row = Box(0, 0, 10, 10)
        self.assertEqual(pick_category(row, None, {"sans": 0.50, "serif": 0.52}), SANS)
        self.assertEqual(pick_category(row, None, {"mono": 0.80, "sans": 0.40}), MONO)


class InterpretTests(unittest.TestCase):
    def setUp(self) -> None:
        self.entry = entry_look("light", None, 16)
        self.previous = Look("#112233", 18, SERIF)

    def test_a_row_supplies_ink_size_and_category(self) -> None:
        outcome = interpret(
            height=15,
            ink="#222222",
            box=Box(0, 0, 30, 15),
            background=(255, 255, 255),
            report=FontReport("Consolas", Box(0, 0, 30, 15)),
            scores=None,
            previous=None,
            entry=self.entry,
            failed=False,
        )
        self.assertEqual(outcome.ink, "#222222")
        self.assertEqual(outcome.px, 15)
        self.assertEqual(outcome.category, MONO)

    def test_no_row_keeps_the_previous_size_and_font(self) -> None:
        outcome = interpret(
            height=None,
            ink=None,
            box=None,
            background=(255, 255, 255),
            report=None,
            scores=None,
            previous=self.previous,
            entry=self.entry,
            failed=False,
        )
        self.assertEqual(outcome.ink, "#1C1C1C")
        self.assertEqual(outcome.px, 18)
        self.assertEqual(outcome.category, SERIF)

    def test_no_row_and_no_previous_keeps_builtin_metrics(self) -> None:
        outcome = interpret(
            height=None,
            ink=None,
            box=None,
            background=(0, 0, 0),
            report=None,
            scores=None,
            previous=None,
            entry=self.entry,
            failed=False,
        )
        self.assertEqual(outcome.ink, "#F5F5F5")
        self.assertIsNone(outcome.px)
        self.assertIsNone(outcome.category)

    def test_failed_grab_keeps_the_whole_previous_look(self) -> None:
        outcome = interpret(
            height=None,
            ink=None,
            box=None,
            background=None,
            report=None,
            scores=None,
            previous=self.previous,
            entry=self.entry,
            failed=True,
        )
        self.assertEqual(outcome.ink, "#112233")
        self.assertEqual(outcome.px, 18)
        self.assertEqual(outcome.category, SERIF)

    def test_failed_grab_without_a_sample_uses_the_entry_ink_only(self) -> None:
        custom = entry_look("custom", "#AA5500", 18)
        outcome = interpret(
            height=None,
            ink=None,
            box=None,
            background=None,
            report=None,
            scores=None,
            previous=None,
            entry=custom,
            failed=True,
        )
        self.assertEqual(outcome.ink, "#AA5500")
        self.assertIsNone(outcome.px)
        self.assertIsNone(outcome.category)


class StoreTests(unittest.TestCase):
    def test_chameleon_looks_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "study.db")
            try:
                store.save_state(
                    AppState(
                        hidden=False,
                        active_source="ielts",
                        word="alpha",
                        style_preset="chameleon",
                        button_preset="dark",
                        entry_preset="custom",
                        entry_text="#112233",
                        entry_button="dark",
                        card_ink="#445566",
                        card_px=18,
                        card_font="serif",
                        strip_ink="#778899",
                        strip_px=14,
                        strip_font="mono",
                    )
                )
                loaded = store.load_state()
            finally:
                store.close()
        self.assertEqual(loaded.style_preset, "chameleon")
        self.assertEqual(loaded.button_preset, "dark")
        self.assertEqual(loaded.entry_preset, "custom")
        self.assertEqual(loaded.entry_text, "#112233")
        self.assertEqual(loaded.entry_button, "dark")
        self.assertEqual(loaded.card_ink, "#445566")
        self.assertEqual(loaded.card_px, 18)
        self.assertEqual(loaded.card_font, "serif")
        self.assertEqual(loaded.strip_ink, "#778899")
        self.assertEqual(loaded.strip_px, 14)
        self.assertEqual(loaded.strip_font, "mono")


class PaletteTests(unittest.TestCase):
    def test_chameleon_uses_the_sampled_ink_and_keeps_the_button_wash(self) -> None:
        palette = palette_for("chameleon", "#336699", None, None, "light")
        self.assertEqual(palette.word, "#336699")
        self.assertEqual(palette.button_fg, "#336699")
        self.assertEqual(palette.known_bg, LIGHT.known_bg)
        self.assertEqual(palette.fill, (0, 0, 0, 0))
