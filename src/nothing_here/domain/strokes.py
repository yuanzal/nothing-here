"""从一张截图里找出高度整齐的笔画排，并按正方形距离挑选。"""

from __future__ import annotations

from dataclasses import dataclass

from nothing_here.domain.chameleon import (
    SEARCH_LIMIT,
    Box,
    FontReport,
    Look,
    Outcome,
    interpret,
)

_INK_GAP = 48


@dataclass(frozen=True)
class StrokeRow:
    box: Box
    height: int
    ink: str
    area: int


@dataclass
class _Blob:
    x0: int
    y0: int
    x1: int
    y1: int
    area: int


def stroke_rows(pixels: list[list[tuple[int, int, int]]]) -> list[StrokeRow]:
    if not pixels or not pixels[0]:
        return []
    mask = _ink_mask(pixels)
    blobs = _blobs(mask)
    grouped = _group_rows(blobs)
    rows: list[StrokeRow] = []
    for members in grouped:
        if not _is_text(members):
            continue
        x0 = min(blob.x0 for blob in members)
        y0 = min(blob.y0 for blob in members)
        x1 = max(blob.x1 for blob in members)
        y1 = max(blob.y1 for blob in members)
        heights = sorted(blob.y1 - blob.y0 for blob in members)
        # 外框会把行距算进去。按每一列连续墨迹的高度取中位数，才是这一行字本身。
        height = _glyph_height(mask, x0, y0, x1, y1) or heights[len(heights) // 2]
        area = sum(blob.area for blob in members)
        ink = _ink_hex(pixels, mask, x0, y0, x1, y1)
        rows.append(StrokeRow(Box(x0, y0, x1 - x0, y1 - y0), height, ink, area))
    return rows


def choose_row(rows: list[StrokeRow], target: Box, limit: int = SEARCH_LIMIT) -> StrokeRow | None:
    inside = [row for row in rows if _overlaps(row.box, target)]
    if inside:
        return max(inside, key=lambda row: row.area)
    ranked: list[tuple[int, int, StrokeRow]] = []
    for row in rows:
        gap = _square_gap(target, row.box)
        if gap <= limit:
            ranked.append((gap, -row.area, row))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1]))
    return ranked[0][2]


def assess_image(
    pixels: list[list[tuple[int, int, int]]] | None,
    widget: Box,
    *,
    report: FontReport | None,
    scores: dict[str, float] | None,
    previous: Look | None,
    entry: Look,
    scale: float = 1.0,
    rows: list[StrokeRow] | None = None,
) -> Outcome:
    if not pixels or not pixels[0]:
        return interpret(
            height=None,
            ink=None,
            box=None,
            background=None,
            report=None,
            scores=None,
            previous=previous,
            entry=entry,
            failed=True,
        )
    factor = scale if scale > 0 else 1.0
    limit = max(1, round(SEARCH_LIMIT * factor))
    chosen = choose_row(rows if rows is not None else stroke_rows(pixels), widget, limit)
    background = region_color(pixels, widget)
    if chosen is None:
        return interpret(
            height=None,
            ink=None,
            box=None,
            background=background,
            report=None,
            scores=None,
            previous=previous,
            entry=entry,
            failed=False,
        )
    return interpret(
        height=max(1, round(chosen.height / factor)),
        ink=chosen.ink,
        box=chosen.box,
        background=background,
        report=report,
        scores=scores,
        previous=previous,
        entry=entry,
        failed=False,
    )


def crop_ink(pixels: list[list[tuple[int, int, int]]], box: Box) -> list[list[bool]]:
    if not pixels or not pixels[0]:
        return []
    height = len(pixels)
    width = len(pixels[0])
    x0 = max(0, box.x)
    y0 = max(0, box.y)
    x1 = min(width, box.x + max(0, box.w))
    y1 = min(height, box.y + max(0, box.h))
    if x0 >= x1 or y0 >= y1:
        return []
    cropped = [row[x0:x1] for row in pixels[y0:y1]]
    return _ink_mask(cropped)


def ink_profile(mask: list[list[bool]], buckets: int = 24) -> list[float]:
    if buckets <= 0:
        return []
    if not mask or not mask[0]:
        return [0.0] * buckets
    height = len(mask)
    width = len(mask[0])
    columns = [
        sum(1 for y in range(height) if mask[y][x]) / height
        for x in range(width)
    ]
    profile: list[float] = []
    for index in range(buckets):
        start = int(index * width / buckets)
        end = max(start + 1, int((index + 1) * width / buckets))
        chunk = columns[start:end] or [0.0]
        profile.append(sum(chunk) / len(chunk))
    return profile


def profile_score(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    return 1.0 - sum(abs(a - b) for a, b in zip(left, right)) / len(left)


def region_color(pixels: list[list[tuple[int, int, int]]], box: Box) -> tuple[int, int, int]:
    if not pixels or not pixels[0]:
        return (255, 255, 255)
    height = len(pixels)
    width = len(pixels[0])
    x0 = max(0, box.x)
    y0 = max(0, box.y)
    x1 = min(width, box.x + box.w)
    y1 = min(height, box.y + box.h)
    if x0 >= x1 or y0 >= y1:
        return (255, 255, 255)
    red = green = blue = count = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            pixel = pixels[y][x]
            red += pixel[0]
            green += pixel[1]
            blue += pixel[2]
            count += 1
    return (red // count, green // count, blue // count)


def _glyph_height(mask: list[list[bool]], x0: int, y0: int, x1: int, y1: int) -> int:
    runs: list[int] = []
    for x in range(x0, x1):
        run = 0
        for y in range(y0, y1):
            if mask[y][x]:
                run += 1
                continue
            if run >= 4:
                runs.append(run)
            run = 0
        if run >= 4:
            runs.append(run)
    if not runs:
        return 0
    runs.sort()
    return runs[len(runs) // 2]


def _ink_mask(pixels: list[list[tuple[int, int, int]]]) -> list[list[bool]]:
    mask: list[list[bool]] = []
    for row in pixels:
        levels = [_luma(pixel) for pixel in row]
        background = _median(levels)
        mask.append([abs(level - background) >= _INK_GAP for level in levels])
    return mask


def _blobs(mask: list[list[bool]]) -> list[_Blob]:
    height = len(mask)
    width = len(mask[0]) if height else 0
    seen = [[False for _ in range(width)] for _ in range(height)]
    blobs: list[_Blob] = []
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            queue = [(x, y)]
            seen[y][x] = True
            x0 = x1 = x
            y0 = y1 = y
            area = 0
            while queue:
                cx, cy = queue.pop()
                area += 1
                x0 = min(x0, cx)
                y0 = min(y0, cy)
                x1 = max(x1, cx)
                y1 = max(y1, cy)
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if nx < 0 or ny < 0 or nx >= width or ny >= height:
                        continue
                    if seen[ny][nx] or not mask[ny][nx]:
                        continue
                    seen[ny][nx] = True
                    queue.append((nx, ny))
            blobs.append(_Blob(x0, y0, x1 + 1, y1 + 1, area))
    return blobs


def _group_rows(blobs: list[_Blob]) -> list[list[_Blob]]:
    usable = [blob for blob in blobs if 4 <= (blob.y1 - blob.y0) <= 64]
    usable.sort(key=lambda blob: (blob.y0, blob.x0))
    groups: list[list[_Blob]] = []
    for blob in usable:
        placed = False
        for group in groups:
            if _aligned(blob, group):
                group.append(blob)
                placed = True
                break
        if not placed:
            groups.append([blob])
    return groups


def _aligned(blob: _Blob, group: list[_Blob]) -> bool:
    height = blob.y1 - blob.y0
    bottoms = sorted(item.y1 for item in group)
    bottom = bottoms[len(bottoms) // 2]
    if abs(blob.y1 - bottom) > max(2, int(0.4 * height)):
        return False
    heights = sorted(item.y1 - item.y0 for item in group)
    typical = heights[len(heights) // 2]
    if typical <= 0:
        return False
    ratio = height / typical
    return 0.65 <= ratio <= 1.35


def _is_text(members: list[_Blob]) -> bool:
    if len(members) >= 2:
        return True
    blob = members[0]
    return (blob.x1 - blob.x0) >= 2 * (blob.y1 - blob.y0)


def _ink_hex(
    pixels: list[list[tuple[int, int, int]]],
    mask: list[list[bool]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
) -> str:
    samples: list[tuple[int, int, int]] = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            if mask[y][x]:
                samples.append(pixels[y][x])
    if not samples:
        return "#1C1C1C"
    reds = sorted(pixel[0] for pixel in samples)
    greens = sorted(pixel[1] for pixel in samples)
    blues = sorted(pixel[2] for pixel in samples)
    mid = len(samples) // 2
    return f"#{reds[mid]:02X}{greens[mid]:02X}{blues[mid]:02X}"


def _square_gap(target: Box, box: Box) -> int:
    if box.x + box.w <= target.x:
        dx = target.x - (box.x + box.w)
    elif target.x + target.w <= box.x:
        dx = box.x - (target.x + target.w)
    else:
        dx = 0
    if box.y + box.h <= target.y:
        dy = target.y - (box.y + box.h)
    elif target.y + target.h <= box.y:
        dy = box.y - (target.y + target.h)
    else:
        dy = 0
    return max(dx, dy)


def _overlaps(left: Box, right: Box) -> bool:
    return (
        left.x < right.x + right.w
        and right.x < left.x + left.w
        and left.y < right.y + right.h
        and right.y < left.y + left.h
    )


def _luma(pixel: tuple[int, int, int]) -> int:
    red, green, blue = pixel
    return (red * 54 + green * 183 + blue * 19) >> 8


def _median(values: list[int]) -> int:
    ordered = sorted(values)
    return ordered[len(ordered) // 2]
