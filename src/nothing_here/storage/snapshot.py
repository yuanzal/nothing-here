"""Pack and apply a learning snapshot. No HTTP, no Qt.

Mirrors server/snapshot.py field set: words, daily, books. Leaves loaf, style,
position and hotkeys on the machine.
"""

from __future__ import annotations

from typing import Any, Optional

from nothing_here.domain.daily import GOAL_DEFAULT, clamp_goal
from nothing_here.storage.db import DailyRecord, Store

VERSION = 1
MAX_BOOKS = 50
MAX_BOOK_CHARS = 20 * 1024 * 1024
_SPELL_MODES = frozenset({"normal", "invite", "spelling"})


class SnapshotError(ValueError):
    pass


def pack_snapshot(store: Store) -> dict:
    state = store.load_state()
    daily = store.load_daily()
    books: list[dict] = []
    for book in store.list_books():
        if len(books) >= MAX_BOOKS:
            break
        text = store.read_book_text(book.book_id)
        books.append(
            {
                "book_id": book.book_id,
                "title": book.title,
                "text": text,
                "imported_at": book.imported_at,
                "offset": book.offset,
            }
        )
    known = {book["book_id"] for book in books}
    current_book = state.current_book if state.current_book in known else None
    return {
        "version": VERSION,
        "active_source": state.active_source,
        "daily_goal": clamp_goal(state.daily_goal),
        "current_book": current_book,
        "word": state.word,
        "progress": [
            {"word": word, "correct": correct, "reviews": reviews}
            for word, (correct, reviews) in store.all_progress().items()
        ],
        "slain": [{"word": word, "slain_at": slain_at} for word, slain_at in store.list_slain()],
        "daily": _daily_payload(daily),
        "books": books,
    }


def apply_snapshot(store: Store, raw: Any) -> None:
    store.replace_learning(_normalize(raw))


def _daily_payload(daily: Optional[DailyRecord]) -> dict:
    if daily is None:
        return {
            "day": "",
            "collected": [],
            "queue": [],
            "phase": 0,
            "spell_mode": "normal",
            "spell_cooldown": 0,
            "spell_mute": False,
            "spell_tray": False,
            "spell_misses": 0,
            "spell_example_open": False,
        }
    return {
        "day": daily.day,
        "collected": list(daily.collected),
        "queue": list(daily.queue),
        "phase": daily.phase,
        "spell_mode": daily.spell_mode,
        "spell_cooldown": daily.spell_cooldown,
        "spell_mute": daily.spell_mute,
        "spell_tray": daily.spell_tray,
        "spell_misses": daily.spell_misses,
        "spell_example_open": daily.spell_example_open,
    }


def _normalize(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise SnapshotError("快照必须是对象")
    inner = raw.get("snapshot") if isinstance(raw.get("snapshot"), dict) else raw
    version = inner.get("version", VERSION)
    if version != VERSION:
        raise SnapshotError("不支持的快照版本")
    books = _books(inner.get("books", []))
    current_book = _optional_text(inner.get("current_book"))
    if current_book is not None and current_book not in {book["book_id"] for book in books}:
        current_book = None
    return {
        "version": VERSION,
        "active_source": _text(inner.get("active_source"), "ielts")[:40],
        "daily_goal": clamp_goal(_as_int(inner.get("daily_goal"), GOAL_DEFAULT)),
        "current_book": current_book,
        "word": _optional_text(inner.get("word")),
        "progress": _progress(inner.get("progress", [])),
        "slain": _slain(inner.get("slain", [])),
        "daily": _daily(inner.get("daily")),
        "books": books,
    }


def _books(value: Any) -> list[dict]:
    if not isinstance(value, list):
        raise SnapshotError("books 必须是列表")
    if len(value) > MAX_BOOKS:
        raise SnapshotError(f"每个账号最多 {MAX_BOOKS} 本书")
    books: list[dict] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise SnapshotError("书必须是对象")
        book_id = _text(item.get("book_id"), "").strip()
        if not book_id or book_id in seen:
            raise SnapshotError("书的 id 无效")
        text = item.get("text")
        if not isinstance(text, str):
            raise SnapshotError("书必须有正文")
        if len(text.encode("utf-8")) > MAX_BOOK_CHARS:
            raise SnapshotError("单本正文不能超过 20MB")
        seen.add(book_id)
        books.append(
            {
                "book_id": book_id[:64],
                "title": _text(item.get("title"), "未命名")[:200],
                "text": text,
                "imported_at": max(0, _as_int(item.get("imported_at"), 0)),
                "offset": max(0, min(_as_int(item.get("offset"), 0), len(text))),
            }
        )
    return books


def _progress(value: Any) -> list[dict]:
    if not isinstance(value, list):
        raise SnapshotError("progress 必须是列表")
    rows: list[dict] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        word = _text(item.get("word"), "").casefold()
        if not word or word in seen:
            continue
        seen.add(word)
        rows.append(
            {
                "word": word[:200],
                "correct": max(0, _as_int(item.get("correct"), 0)),
                "reviews": max(0, _as_int(item.get("reviews"), 0)),
            }
        )
    return rows


def _slain(value: Any) -> list[dict]:
    if not isinstance(value, list):
        raise SnapshotError("slain 必须是列表")
    rows: list[dict] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        word = _text(item.get("word"), "").casefold()
        if not word or word in seen:
            continue
        seen.add(word)
        rows.append({"word": word[:200], "slain_at": max(0, _as_int(item.get("slain_at"), 0))})
    return rows


def _daily(value: Any) -> dict:
    if not isinstance(value, dict):
        value = {}
    mode = _text(value.get("spell_mode"), "normal")
    if mode not in _SPELL_MODES:
        mode = "normal"
    return {
        "day": _text(value.get("day"), "")[:16],
        "collected": _word_list(value.get("collected")),
        "queue": _word_list(value.get("queue")),
        "phase": max(0, _as_int(value.get("phase"), 0)),
        "spell_mode": mode,
        "spell_cooldown": max(0, _as_int(value.get("spell_cooldown"), 0)),
        "spell_mute": bool(value.get("spell_mute")),
        "spell_tray": bool(value.get("spell_tray")),
        "spell_misses": max(0, _as_int(value.get("spell_misses"), 0)),
        "spell_example_open": bool(value.get("spell_example_open")),
    }


def _word_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    words: list[str] = []
    for item in value:
        text = str(item).casefold().strip()
        if text:
            words.append(text[:200])
    return words


def _text(value: Any, default: str) -> str:
    if value is None:
        return default
    return str(value)


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text[:200] if text else None


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
