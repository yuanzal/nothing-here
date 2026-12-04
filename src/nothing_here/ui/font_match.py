"""把同一段文字用三款字体画出来，和截图里的笔画比对。"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter

from nothing_here.domain.chameleon import CATEGORIES, families
from nothing_here.domain.strokes import ink_profile, profile_score


def category_scores(text: str, px: int, observed: list[list[bool]]) -> dict[str, float]:
    sample = " ".join(text.split())[:32]
    if not sample or not observed or not observed[0]:
        return {}
    observed_profile = ink_profile(observed)
    width = max(8, len(observed[0]))
    height = max(8, len(observed))
    scores: dict[str, float] = {}
    for category in CATEGORIES:
        latin, cjk = families(category)
        rendered = _render_mask(sample, latin, cjk, px, width, height)
        scores[category] = profile_score(observed_profile, ink_profile(rendered))
    return scores


def _render_mask(
    text: str,
    latin: str,
    cjk: str,
    px: int,
    width: int,
    height: int,
) -> list[list[bool]]:
    image = QImage(max(1, width), max(1, height), QImage.Format.Format_RGB32)
    image.fill(QColor(255, 255, 255))
    painter = QPainter(image)
    font = QFont(latin)
    font.setFamilies([latin, cjk])
    font.setPixelSize(max(1, px))
    painter.setFont(font)
    painter.setPen(QColor(0, 0, 0))
    painter.drawText(
        image.rect(),
        int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
        text,
    )
    painter.end()
    mask: list[list[bool]] = []
    for y in range(image.height()):
        mask.append([image.pixelColor(x, y).lightness() < 180 for x in range(image.width())])
    return mask
