"""向窗口询问某个点上的字体名。问不到就返回 None。"""

from __future__ import annotations

from typing import Optional

from nothing_here.domain.chameleon import Box, FontReport

_UIA = None


def probe_point(x: int, y: int) -> Optional[FontReport]:
    try:
        return _probe(x, y)
    except Exception:
        return None


def _probe(x: int, y: int) -> Optional[FontReport]:
    uia, symbols = _client()
    point = symbols["tagPOINT"](int(x), int(y))
    element = uia.ElementFromPoint(point)
    pattern = _text_pattern(uia, element, symbols)
    if pattern is None:
        return None
    found = pattern.RangeFromPoint(point)
    text = str(found.GetText(40) or "").replace("\r", "").replace("\n", "")
    name = _variant_text(found.GetAttributeValue(symbols["UIA_FontNameAttributeId"]))
    rects = found.GetBoundingRectangles()
    box = _first_box(rects)
    if box is None or (not name and not text):
        return None
    return FontReport(name or "", box, text)


def _client():
    global _UIA
    if _UIA is not None:
        return _UIA
    import comtypes.client
    from comtypes.gen.UIAutomationClient import (
        CUIAutomation,
        IUIAutomation,
        IUIAutomationTextPattern,
        UIA_FontNameAttributeId,
        UIA_TextPatternId,
        tagPOINT,
    )

    comtypes.client.GetModule("UIAutomationCore.dll")
    uia = comtypes.client.CreateObject(CUIAutomation, interface=IUIAutomation)
    _UIA = (
        uia,
        {
            "tagPOINT": tagPOINT,
            "IUIAutomationTextPattern": IUIAutomationTextPattern,
            "UIA_FontNameAttributeId": UIA_FontNameAttributeId,
            "UIA_TextPatternId": UIA_TextPatternId,
        },
    )
    return _UIA


def _text_pattern(uia, element, symbols):
    pattern_id = symbols["UIA_TextPatternId"]
    interface = symbols["IUIAutomationTextPattern"]
    walker = uia.RawViewWalker
    current = element
    for _ in range(8):
        if current is None:
            return None
        try:
            raw = current.GetCurrentPattern(pattern_id)
        except Exception:
            raw = None
        if raw:
            try:
                return raw.QueryInterface(interface)
            except Exception:
                return None
        try:
            current = walker.GetParentElement(current)
        except Exception:
            return None
    return None


def _variant_text(value) -> str:
    if value is None:
        return ""
    text = getattr(value, "value", value)
    if text is None:
        return ""
    rendered = str(text).strip()
    if rendered.lower() in {"none", "null"}:
        return ""
    return rendered


def _first_box(rects) -> Optional[Box]:
    values = list(rects or [])
    if len(values) < 4:
        return None
    x, y, w, h = (int(values[0]), int(values[1]), int(values[2]), int(values[3]))
    if w <= 0 or h <= 0:
        return None
    return Box(x, y, w, h)
