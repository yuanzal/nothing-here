import unittest

from nothing_here.domain.chameleon import SEARCH_LIMIT, Box, entry_look
from nothing_here.domain.strokes import assess_image, choose_row, ink_profile, profile_score, stroke_rows


def _canvas(width: int, height: int, color: tuple[int, int, int] = (255, 255, 255)):
    return [[color for _ in range(width)] for _ in range(height)]


def _bars(
    image,
    x: int,
    y: int,
    count: int,
    height: int,
    width: int = 2,
    gap: int = 2,
    color: tuple[int, int, int] = (20, 20, 20),
) -> None:
    for index in range(count):
        left = x + index * (width + gap)
        for dy in range(height):
            for dx in range(width):
                image[y + dy][left + dx] = color


class StrokeRowTests(unittest.TestCase):
    def test_a_row_of_strokes_is_found(self) -> None:
        image = _canvas(40, 24)
        _bars(image, 4, 4, count=4, height=12)
        rows = stroke_rows(image)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].height, 12)
        self.assertEqual(rows[0].ink, "#141414")

    def test_one_square_blob_is_not_text(self) -> None:
        image = _canvas(30, 30)
        for y in range(8, 20):
            for x in range(8, 20):
                image[y][x] = (0, 0, 0)
        self.assertEqual(stroke_rows(image), [])

    def test_a_bridge_between_two_lines_keeps_the_line_height(self) -> None:
        image = _canvas(90, 36)
        _bars(image, 2, 2, count=10, height=8, width=4, gap=2)
        _bars(image, 2, 18, count=10, height=8, width=4, gap=2)
        for index in range(10):
            left = 2 + index * (4 + 2)
            for y in range(10, 18):
                image[y][left] = (20, 20, 20)
        rows = stroke_rows(image)
        tall = max(rows, key=lambda row: row.box.h)
        self.assertGreater(tall.box.h, 20)
        self.assertLessEqual(tall.height, 10)

    def test_the_larger_row_under_the_card_wins(self) -> None:
        image = _canvas(80, 40)
        _bars(image, 2, 2, count=2, height=8)
        _bars(image, 2, 20, count=6, height=10)
        chosen = choose_row(stroke_rows(image), Box(0, 0, 80, 40), SEARCH_LIMIT)
        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertEqual(chosen.height, 10)

    def test_square_search_picks_the_nearer_row_within_480(self) -> None:
        image = _canvas(200, 80)
        _bars(image, 70, 30, count=3, height=10)
        _bars(image, 160, 30, count=3, height=14)
        chosen = choose_row(stroke_rows(image), Box(0, 20, 20, 20), SEARCH_LIMIT)
        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertEqual(chosen.height, 10)

    def test_rows_past_the_limit_are_ignored(self) -> None:
        image = _canvas(40, 20)
        _bars(image, 4, 4, count=3, height=10)
        chosen = choose_row(stroke_rows(image), Box(600, 0, 20, 20), SEARCH_LIMIT)
        self.assertIsNone(chosen)

    def test_assess_uses_the_nearby_row_for_size_and_ink(self) -> None:
        image = _canvas(80, 30)
        _bars(image, 40, 8, count=4, height=12)
        outcome = assess_image(
            image,
            Box(0, 4, 20, 20),
            report=None,
            scores=None,
            previous=None,
            entry=entry_look("light", None, 16),
        )
        self.assertEqual(outcome.px, 12)
        self.assertEqual(outcome.ink, "#141414")
        self.assertEqual(outcome.category, "sans")

    def test_scale_turns_device_pixels_back_into_logical_size(self) -> None:
        image = _canvas(90, 40)
        _bars(image, 40, 4, count=4, height=24)
        outcome = assess_image(
            image,
            Box(0, 0, 20, 40),
            report=None,
            scores=None,
            previous=None,
            entry=entry_look("light", None, 16),
            scale=2,
        )
        self.assertEqual(outcome.px, 12)

    def test_identical_profiles_score_higher_than_a_blank(self) -> None:
        mask = [[x % 2 == 0 for x in range(8)] for _ in range(4)]
        blank = [[False for _ in range(8)] for _ in range(4)]
        same = profile_score(ink_profile(mask), ink_profile(mask))
        other = profile_score(ink_profile(mask), ink_profile(blank))
        self.assertGreater(same, other)
