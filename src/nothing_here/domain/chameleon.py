"""变色龙：把屏幕上的一排字收成卡片能画的字色、字号和字体类别。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional

SANS = "sans"
SERIF = "serif"
MONO = "mono"
CATEGORIES = (SANS, SERIF, MONO)

MIN_PX = 12
MAX_PX = 28
SEARCH_LIMIT = 480
SPELL_MIN_PX = 16

INK_ON_LIGHT = "#1C1C1C"
INK_ON_DARK = "#F5F5F5"

_MONO_KEYS = (
    "consolas",
    "courier",
    "cascadia",
    "monospace",
    "menlo",
    "sourcecode",
    "jetbrainsmono",
    "firacode",
    "dejavusansmono",
    "sarasa",
    "等宽",
    "等距",
)
_SERIF_KEYS = (
    "simsun",
    "nsimsun",
    "songti",
    "宋体",
    "新宋",
    "timesnewroman",
    "times",
    "cambria",
    "georgia",
    "palatino",
    "garamond",
    "constantia",
    "fangsong",
    "仿宋",
    "kaiti",
    "楷体",
    "simkai",
    "pmingliu",
    "mingliu",
    "sourcehanserif",
    "思源宋",
    "notoserif",
)
_SANS_KEYS = (
    "microsoftyahei",
    "yahei",
    "微软雅黑",
    "segoe",
    "calibri",
    "arial",
    "helvetica",
    "simhei",
    "黑体",
    "dengxian",
    "等线",
    "pingfang",
    "notosans",
    "sourcehansans",
    "思源黑",
    "malgun",
    "meiryo",
    "yugothic",
    "tahoma",
    "verdana",
    "candara",
    "corbel",
    "aptos",
)


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    w: int
    h: int


@dataclass(frozen=True)
class FontReport:
    name: str
    box: Box
    text: str = ""


@dataclass(frozen=True)
class Look:
    ink: str
    px: int
    category: str


@dataclass(frozen=True)
class Outcome:
    ink: str
    px: Optional[int]
    category: Optional[str]


def classify_font_name(name: str) -> Optional[str]:
    key = "".join(name.casefold().split())
    if not key:
        return None
    if any(token in key for token in _MONO_KEYS):
        return MONO
    if any(token in key for token in _SERIF_KEYS):
        return SERIF
    if any(token in key for token in _SANS_KEYS):
        return SANS
    return None


def clamp_px(px: int) -> int:
    return max(MIN_PX, min(MAX_PX, int(px)))


def spell_px(px: int) -> int:
    return max(SPELL_MIN_PX, clamp_px(px))


def contrast_ink(rgb: tuple[int, int, int]) -> str:
    red, green, blue = rgb
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    if luminance >= 128:
        return INK_ON_LIGHT
    return INK_ON_DARK


def families(category: str) -> tuple[str, str]:
    if category == SERIF:
        return ("SimSun", "SimSun")
    if category == MONO:
        return ("Consolas", "Microsoft YaHei")
    return ("Microsoft YaHei", "Microsoft YaHei")


def entry_look(preset: str, text_color: Optional[str], px: int) -> Look:
    if preset == "dark":
        ink = INK_ON_DARK
    elif preset == "custom" and _hex(text_color):
        ink = _hex(text_color) or INK_ON_LIGHT
    else:
        ink = INK_ON_LIGHT
    return Look(ink, clamp_px(px), SANS)


def pick_category(
    row: Box,
    report: Optional[FontReport],
    scores: Optional[Mapping[str, float]],
) -> str:
    if report is not None and report.name and _overlaps(row, report.box):
        found = classify_font_name(report.name)
        if found is not None:
            return found
    if scores:
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        best_name, best_score = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        if best_name in CATEGORIES and best_score - second >= 0.05:
            return best_name
    return SANS


def interpret(
    *,
    height: Optional[int],
    ink: Optional[str],
    box: Optional[Box],
    background: Optional[tuple[int, int, int]],
    report: Optional[FontReport],
    scores: Optional[Mapping[str, float]],
    previous: Optional[Look],
    entry: Look,
    failed: bool,
) -> Outcome:
    if failed or height is None or ink is None or box is None:
        if failed and previous is not None:
            return Outcome(previous.ink, previous.px, previous.category)
        if failed:
            return Outcome(entry.ink, None, None)
        kept = previous
        bg = background if background is not None else (255, 255, 255)
        if kept is None:
            return Outcome(contrast_ink(bg), None, None)
        return Outcome(contrast_ink(bg), kept.px, kept.category)
    return Outcome(
        _hex(ink) or ink,
        clamp_px(height),
        pick_category(box, report, scores),
    )


def _overlaps(left: Box, right: Box) -> bool:
    return (
        left.x < right.x + right.w
        and right.x < left.x + left.w
        and left.y < right.y + right.h
        and right.y < left.y + left.h
    )


def _hex(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = value.strip().upper()
    if len(text) != 7 or not text.startswith("#"):
        return None
    try:
        int(text[1:], 16)
    except ValueError:
        return None
    return text
