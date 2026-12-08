from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

from nothing_here.domain.loaf import CURRENCIES, DEFAULT_GOODS, Good
from nothing_here.domain.read import disambiguate_title
from nothing_here.domain.spell import MISS_LIMIT
from nothing_here.cloud.client import default_cloud_api
from nothing_here.input.hotkey import DEFAULT_HIDE_HOTKEY, parse_hotkey


def default_db_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        appdata = str(Path.home() / "AppData" / "Roaming")
    folder = Path(appdata) / "NothingHere"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "study.db"


@dataclass(frozen=True)
class AppState:
    hidden: bool
    active_source: str
    word: Optional[str]
    origin: Optional[tuple[int, int]] = None
    floating: bool = False
    daily_goal: int = 10
    style_preset: str = "light"
    text_color: Optional[str] = None
    fill_color: Optional[str] = None
    fill_alpha: Optional[int] = None
    surface_id: str = "word"
    # 自定义时按钮底色仍跟最近一次浅色或黑底走。没选过黑底则为 light。
    button_preset: str = "light"
    read_origin: Optional[tuple[int, int]] = None
    read_card: str = "medium"
    read_font: str = "medium"
    read_leading: str = "medium"
    current_book: Optional[str] = None
    hide_hotkey: str = DEFAULT_HIDE_HOTKEY
    # 进入变色龙时的颜色方案。看板一直用它，采样还没成功时的字色也用它。
    entry_preset: str = "light"
    entry_text: Optional[str] = None
    entry_button: str = "light"
    card_ink: Optional[str] = None
    card_px: Optional[int] = None
    card_font: Optional[str] = None
    strip_ink: Optional[str] = None
    strip_px: Optional[int] = None
    strip_font: Optional[str] = None


@dataclass(frozen=True)
class BookRecord:
    book_id: str
    title: str
    path: str
    imported_at: int
    offset: int


@dataclass(frozen=True)
class LoafRecord:
    hidden: bool = False
    pay_mode: str = "daily"
    daily_amount: str = "0"
    monthly_amount: str = "0"
    unit: str = "CNY"
    display: str = "CNY"
    work_start: Optional[int] = None
    work_end: Optional[int] = None
    lunch_start: Optional[int] = None
    lunch_end: Optional[int] = None
    origin: Optional[tuple[int, int]] = None
    look: str = "plain"
    payday: Optional[int] = None
    board: Optional[tuple[int, int, int, int]] = None
    loafed_day: str = ""
    loafed_seconds: int = 0


@dataclass(frozen=True)
class CloudSession:
    email: str = ""
    token: str = ""
    api: str = ""

    @property
    def logged_in(self) -> bool:
        return bool(self.token)


@dataclass(frozen=True)
class DailyRecord:
    day: str
    collected: tuple[str, ...]
    queue: tuple[str, ...]
    phase: int
    spell_mode: str = "normal"
    spell_cooldown: int = 0
    spell_mute: bool = False
    spell_tray: bool = False
    spell_misses: int = 0
    spell_example_open: bool = False


class Store:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._create()

    def close(self) -> None:
        self._conn.close()

    def _create(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS progress (
                word TEXT PRIMARY KEY,
                correct INTEGER NOT NULL,
                reviews INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                hidden INTEGER NOT NULL,
                active_source TEXT NOT NULL,
                slot1 TEXT,
                slot2 TEXT,
                slot3 TEXT,
                x1 INTEGER,
                y1 INTEGER,
                x2 INTEGER,
                y2 INTEGER,
                x3 INTEGER,
                y3 INTEGER,
                floating INTEGER NOT NULL DEFAULT 0,
                daily_goal INTEGER NOT NULL DEFAULT 10,
                style_preset TEXT NOT NULL DEFAULT 'light',
                text_color TEXT,
                fill_color TEXT,
                fill_alpha INTEGER,
                surface_id TEXT NOT NULL DEFAULT 'word',
                button_preset TEXT NOT NULL DEFAULT 'light',
                hide_hotkey TEXT NOT NULL DEFAULT 'ctrl+alt+s'
            );

            CREATE TABLE IF NOT EXISTS slain (
                word TEXT PRIMARY KEY,
                slain_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS books (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                path TEXT NOT NULL,
                imported_at INTEGER NOT NULL,
                offset INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS daily_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                day TEXT NOT NULL,
                collected TEXT NOT NULL,
                queue TEXT NOT NULL,
                phase INTEGER NOT NULL,
                spell_mode TEXT NOT NULL DEFAULT 'normal',
                spell_cooldown INTEGER NOT NULL DEFAULT 0,
                spell_mute INTEGER NOT NULL DEFAULT 0,
                spell_tray INTEGER NOT NULL DEFAULT 0,
                spell_misses INTEGER NOT NULL DEFAULT 0,
                spell_example_open INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS loaf_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                hidden INTEGER NOT NULL DEFAULT 0,
                pay_mode TEXT NOT NULL DEFAULT 'daily',
                daily_amount TEXT NOT NULL DEFAULT '0',
                monthly_amount TEXT NOT NULL DEFAULT '0',
                unit TEXT NOT NULL DEFAULT 'CNY',
                display TEXT NOT NULL DEFAULT 'CNY',
                work_start INTEGER,
                work_end INTEGER,
                lunch_start INTEGER,
                lunch_end INTEGER,
                x INTEGER,
                y INTEGER,
                look TEXT NOT NULL DEFAULT 'plain',
                payday INTEGER,
                board_x INTEGER,
                board_y INTEGER,
                board_w INTEGER,
                board_h INTEGER,
                loafed_day TEXT NOT NULL DEFAULT '',
                loafed_seconds INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS loaf_good (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                price TEXT NOT NULL,
                unit_label TEXT NOT NULL,
                shown INTEGER NOT NULL DEFAULT 0,
                place INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS loaf_day (
                day TEXT PRIMARY KEY,
                amount TEXT NOT NULL,
                loaf_seconds INTEGER NOT NULL DEFAULT 0,
                loaf_amount TEXT NOT NULL DEFAULT '0'
            );

            CREATE TABLE IF NOT EXISTS ui_skin (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                skin TEXT NOT NULL DEFAULT 'plain'
            );

            CREATE TABLE IF NOT EXISTS fx_cache (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                attempted_on TEXT NOT NULL DEFAULT '',
                rates_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS cloud_session (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                email TEXT NOT NULL DEFAULT '',
                token TEXT NOT NULL DEFAULT '',
                api TEXT NOT NULL DEFAULT 'http://127.0.0.1:8787'
            );
            """
        )
        self._ensure_columns()
        self._conn.commit()

    def _ensure_columns(self) -> None:
        existing = {str(row[1]) for row in self._conn.execute("PRAGMA table_info(app_state)")}
        for name in ("x1", "y1", "x2", "y2", "x3", "y3"):
            if name not in existing:
                self._conn.execute(f"ALTER TABLE app_state ADD COLUMN {name} INTEGER")
        if "floating" not in existing:
            self._conn.execute(
                "ALTER TABLE app_state ADD COLUMN floating INTEGER NOT NULL DEFAULT 0"
            )
        if "daily_goal" not in existing:
            self._conn.execute(
                "ALTER TABLE app_state ADD COLUMN daily_goal INTEGER NOT NULL DEFAULT 10"
            )
        if "style_preset" not in existing:
            self._conn.execute(
                "ALTER TABLE app_state ADD COLUMN style_preset TEXT NOT NULL DEFAULT 'light'"
            )
        if "text_color" not in existing:
            self._conn.execute("ALTER TABLE app_state ADD COLUMN text_color TEXT")
        if "fill_color" not in existing:
            self._conn.execute("ALTER TABLE app_state ADD COLUMN fill_color TEXT")
        if "fill_alpha" not in existing:
            self._conn.execute("ALTER TABLE app_state ADD COLUMN fill_alpha INTEGER")
        if "surface_id" not in existing:
            self._conn.execute(
                "ALTER TABLE app_state ADD COLUMN surface_id TEXT NOT NULL DEFAULT 'word'"
            )
        if "button_preset" not in existing:
            self._conn.execute(
                "ALTER TABLE app_state ADD COLUMN button_preset TEXT NOT NULL DEFAULT 'light'"
            )
        read_columns = (
            ("read_x", "INTEGER"),
            ("read_y", "INTEGER"),
            ("read_card", "TEXT NOT NULL DEFAULT 'medium'"),
            ("read_font", "TEXT NOT NULL DEFAULT 'medium'"),
            ("read_leading", "TEXT NOT NULL DEFAULT 'medium'"),
            ("current_book", "TEXT"),
        )
        for name, decl in read_columns:
            if name not in existing:
                self._conn.execute(f"ALTER TABLE app_state ADD COLUMN {name} {decl}")
        if "hide_hotkey" not in existing:
            self._conn.execute(
                "ALTER TABLE app_state ADD COLUMN hide_hotkey TEXT NOT NULL DEFAULT 'ctrl+alt+s'"
            )
        chameleon_columns = (
            ("entry_preset", "TEXT NOT NULL DEFAULT 'light'"),
            ("entry_text", "TEXT"),
            ("entry_button", "TEXT NOT NULL DEFAULT 'light'"),
            ("card_ink", "TEXT"),
            ("card_px", "INTEGER"),
            ("card_font", "TEXT"),
            ("strip_ink", "TEXT"),
            ("strip_px", "INTEGER"),
            ("strip_font", "TEXT"),
        )
        for name, decl in chameleon_columns:
            if name not in existing:
                self._conn.execute(f"ALTER TABLE app_state ADD COLUMN {name} {decl}")
        daily_cols = {str(row[1]) for row in self._conn.execute("PRAGMA table_info(daily_state)")}
        daily_defaults = (
            ("spell_mode", "TEXT NOT NULL DEFAULT 'normal'"),
            ("spell_cooldown", "INTEGER NOT NULL DEFAULT 0"),
            ("spell_mute", "INTEGER NOT NULL DEFAULT 0"),
            ("spell_tray", "INTEGER NOT NULL DEFAULT 0"),
            ("spell_misses", "INTEGER NOT NULL DEFAULT 0"),
            ("spell_example_open", "INTEGER NOT NULL DEFAULT 0"),
        )
        for name, decl in daily_defaults:
            if name not in daily_cols:
                self._conn.execute(f"ALTER TABLE daily_state ADD COLUMN {name} {decl}")
        loaf_cols = {str(row[1]) for row in self._conn.execute("PRAGMA table_info(loaf_state)")}
        if loaf_cols and "look" not in loaf_cols:
            self._conn.execute(
                "ALTER TABLE loaf_state ADD COLUMN look TEXT NOT NULL DEFAULT 'plain'"
            )
        loaf_adds = (
            ("payday", "INTEGER"),
            ("board_x", "INTEGER"),
            ("board_y", "INTEGER"),
            ("board_w", "INTEGER"),
            ("board_h", "INTEGER"),
            ("loafed_day", "TEXT NOT NULL DEFAULT ''"),
            ("loafed_seconds", "INTEGER NOT NULL DEFAULT 0"),
        )
        for name, decl in loaf_adds:
            if loaf_cols and name not in loaf_cols:
                self._conn.execute(f"ALTER TABLE loaf_state ADD COLUMN {name} {decl}")
                loaf_cols.add(name)
        day_cols = {str(row[1]) for row in self._conn.execute("PRAGMA table_info(loaf_day)")}
        if day_cols and "loaf_seconds" not in day_cols:
            self._conn.execute(
                "ALTER TABLE loaf_day ADD COLUMN loaf_seconds INTEGER NOT NULL DEFAULT 0"
            )
        if day_cols and "loaf_amount" not in day_cols:
            self._conn.execute(
                "ALTER TABLE loaf_day ADD COLUMN loaf_amount TEXT NOT NULL DEFAULT '0'"
            )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS loaf_good (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                price TEXT NOT NULL,
                unit_label TEXT NOT NULL,
                shown INTEGER NOT NULL DEFAULT 0,
                place INTEGER NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS loaf_day (
                day TEXT PRIMARY KEY,
                amount TEXT NOT NULL
            )
            """
        )

    def get_progress(self, word: str) -> tuple[int, int]:
        row = self._conn.execute(
            "SELECT correct, reviews FROM progress WHERE word = ?",
            (word.casefold(),),
        ).fetchone()
        if row is None:
            return 0, 0
        return int(row[0]), int(row[1])

    def all_progress(self) -> dict[str, tuple[int, int]]:
        rows = self._conn.execute("SELECT word, correct, reviews FROM progress")
        return {str(word): (int(correct), int(reviews)) for word, correct, reviews in rows}

    def record(self, word: str, known: bool) -> tuple[int, int]:
        key = word.casefold()
        correct, reviews = self.get_progress(key)
        reviews += 1
        if known:
            correct += 1
        self._conn.execute(
            """
            INSERT INTO progress(word, correct, reviews)
            VALUES (?, ?, ?)
            ON CONFLICT(word) DO UPDATE SET
                correct = excluded.correct,
                reviews = excluded.reviews
            """,
            (key, correct, reviews),
        )
        self._conn.commit()
        return correct, reviews

    def slay_word(self, word: str) -> None:
        key = word.casefold()
        nxt = self._conn.execute("SELECT COALESCE(MAX(slain_at), 0) + 1 FROM slain").fetchone()
        slain_at = int(nxt[0]) if nxt else 1
        self._conn.execute(
            """
            INSERT INTO slain(word, slain_at) VALUES (?, ?)
            ON CONFLICT(word) DO UPDATE SET slain_at = excluded.slain_at
            """,
            (key, slain_at),
        )
        self._conn.commit()

    def restore_word(self, word: str) -> None:
        self._conn.execute("DELETE FROM slain WHERE word = ?", (word.casefold(),))
        self._conn.commit()

    def list_slain(self) -> tuple[tuple[str, int], ...]:
        rows = self._conn.execute(
            "SELECT word, slain_at FROM slain ORDER BY slain_at DESC"
        ).fetchall()
        return tuple((str(word), int(slain_at)) for word, slain_at in rows)

    def slain_words(self) -> tuple[str, ...]:
        return tuple(word for word, _slain_at in self.list_slain())

    def load_state(self) -> AppState:
        row = self._conn.execute(
            """
            SELECT hidden, active_source, slot1, slot2, slot3,
                   x1, y1, x2, y2, x3, y3, floating, daily_goal,
                   style_preset, text_color, fill_color, fill_alpha,
                   surface_id, button_preset,
                   read_x, read_y, read_card, read_font, read_leading, current_book,
                   hide_hotkey,
                   entry_preset, entry_text, entry_button,
                   card_ink, card_px, card_font,
                   strip_ink, strip_px, strip_font
            FROM app_state WHERE id = 1
            """
        ).fetchone()
        if row is None:
            return AppState(hidden=False, active_source="ielts", word=None)
        (
            hidden,
            active_source,
            slot1,
            slot2,
            slot3,
            x1,
            y1,
            x2,
            y2,
            x3,
            y3,
            floating,
            daily_goal,
            style_preset,
            text_color,
            fill_color,
            fill_alpha,
            surface_id,
            button_preset,
            read_x,
            read_y,
            read_card,
            read_font,
            read_leading,
            current_book,
            hide_hotkey,
            entry_preset,
            entry_text,
            entry_button,
            card_ink,
            card_px,
            card_font,
            strip_ink,
            strip_px,
            strip_font,
        ) = row
        word, origin = _migrate_current(
            slot1,
            slot2,
            slot3,
            _origin(x1, y1),
            _origin(x2, y2),
            _origin(x3, y3),
        )
        preset, text, fill, alpha, surface, buttons = _style_fields(
            style_preset,
            text_color,
            fill_color,
            fill_alpha,
            surface_id,
            button_preset,
        )
        entry = _entry_fields(entry_preset, entry_text, entry_button)
        card_look = _look_fields(card_ink, card_px, card_font)
        strip_look = _look_fields(strip_ink, strip_px, strip_font)
        return AppState(
            hidden=bool(hidden),
            active_source=str(active_source),
            word=word,
            origin=origin,
            floating=bool(floating),
            daily_goal=int(daily_goal),
            style_preset=preset,
            text_color=text,
            fill_color=fill,
            fill_alpha=alpha,
            surface_id=surface,
            button_preset=buttons,
            read_origin=_origin(read_x, read_y),
            read_card=_choice(read_card, ("tiny", "small", "medium", "large"), "medium"),
            read_font=_choice(read_font, ("tiny", "small", "medium", "large", "huge"), "medium"),
            read_leading=_choice(
                read_leading, ("compact", "tight", "medium", "loose", "airy"), "medium"
            ),
            current_book=_slot(current_book),
            hide_hotkey=parse_hotkey(hide_hotkey) or DEFAULT_HIDE_HOTKEY,
            entry_preset=entry[0],
            entry_text=entry[1],
            entry_button=entry[2],
            card_ink=card_look[0],
            card_px=card_look[1],
            card_font=card_look[2],
            strip_ink=strip_look[0],
            strip_px=strip_look[1],
            strip_font=strip_look[2],
        )

    def save_state(self, state: AppState) -> None:
        x, y = _pair(state.origin)
        read_x, read_y = _pair(state.read_origin)
        self._conn.execute(
            """
            INSERT INTO app_state(
                id, hidden, active_source, slot1, slot2, slot3,
                x1, y1, x2, y2, x3, y3, floating, daily_goal,
                style_preset, text_color, fill_color, fill_alpha,
                surface_id, button_preset,
                read_x, read_y, read_card, read_font, read_leading, current_book,
                hide_hotkey,
                entry_preset, entry_text, entry_button,
                card_ink, card_px, card_font,
                strip_ink, strip_px, strip_font
            )
            VALUES (
                1, ?, ?, ?, NULL, NULL, ?, ?, NULL, NULL, NULL, NULL, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?
            )
            ON CONFLICT(id) DO UPDATE SET
                hidden = excluded.hidden,
                active_source = excluded.active_source,
                slot1 = excluded.slot1,
                slot2 = NULL,
                slot3 = NULL,
                x1 = excluded.x1,
                y1 = excluded.y1,
                x2 = NULL,
                y2 = NULL,
                x3 = NULL,
                y3 = NULL,
                floating = excluded.floating,
                daily_goal = excluded.daily_goal,
                style_preset = excluded.style_preset,
                text_color = excluded.text_color,
                fill_color = excluded.fill_color,
                fill_alpha = excluded.fill_alpha,
                surface_id = excluded.surface_id,
                button_preset = excluded.button_preset,
                read_x = excluded.read_x,
                read_y = excluded.read_y,
                read_card = excluded.read_card,
                read_font = excluded.read_font,
                read_leading = excluded.read_leading,
                current_book = excluded.current_book,
                hide_hotkey = excluded.hide_hotkey,
                entry_preset = excluded.entry_preset,
                entry_text = excluded.entry_text,
                entry_button = excluded.entry_button,
                card_ink = excluded.card_ink,
                card_px = excluded.card_px,
                card_font = excluded.card_font,
                strip_ink = excluded.strip_ink,
                strip_px = excluded.strip_px,
                strip_font = excluded.strip_font
            """,
            (
                1 if state.hidden else 0,
                state.active_source,
                state.word,
                x,
                y,
                1 if state.floating else 0,
                state.daily_goal,
                *_stored_style(state),
                read_x,
                read_y,
                _choice(state.read_card, ("tiny", "small", "medium", "large"), "medium"),
                _choice(state.read_font, ("tiny", "small", "medium", "large", "huge"), "medium"),
                _choice(
                    state.read_leading, ("compact", "tight", "medium", "loose", "airy"), "medium"
                ),
                state.current_book,
                parse_hotkey(state.hide_hotkey) or DEFAULT_HIDE_HOTKEY,
                *_entry_fields(state.entry_preset, state.entry_text, state.entry_button),
                *_look_fields(state.card_ink, state.card_px, state.card_font),
                *_look_fields(state.strip_ink, state.strip_px, state.strip_font),
            ),
        )
        self._conn.commit()

    def list_books(self) -> tuple[BookRecord, ...]:
        rows = self._conn.execute(
            "SELECT id, title, path, imported_at, offset FROM books ORDER BY imported_at, title"
        ).fetchall()
        return tuple(
            BookRecord(
                book_id=str(book_id),
                title=str(title),
                path=str(path),
                imported_at=int(imported_at),
                offset=max(0, int(offset)),
            )
            for book_id, title, path, imported_at, offset in rows
        )

    def add_book(self, stem: str, text: str) -> BookRecord:
        titles = [book.title for book in self.list_books()]
        title = disambiguate_title(titles, stem.strip() or "未命名")
        book_id = uuid.uuid4().hex
        folder = self.path.parent / "books"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{book_id}.txt"
        path.write_text(text, encoding="utf-8")
        imported_at = self._conn.execute(
            "SELECT COALESCE(MAX(imported_at), 0) + 1 FROM books"
        ).fetchone()
        order = int(imported_at[0]) if imported_at else 1
        self._conn.execute(
            """
            INSERT INTO books(id, title, path, imported_at, offset)
            VALUES (?, ?, ?, ?, 0)
            """,
            (book_id, title, str(path), order),
        )
        self._conn.commit()
        return BookRecord(
            book_id=book_id,
            title=title,
            path=str(path),
            imported_at=order,
            offset=0,
        )

    def read_book_text(self, book_id: str) -> str:
        row = self._conn.execute("SELECT path FROM books WHERE id = ?", (book_id,)).fetchone()
        if row is None:
            return ""
        path = Path(str(row[0]))
        if not path.is_file():
            return ""
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def set_book_offset(self, book_id: str, offset: int) -> None:
        self._conn.execute(
            "UPDATE books SET offset = ? WHERE id = ?",
            (max(0, int(offset)), book_id),
        )
        self._conn.commit()

    def set_current_book(self, book_id: Optional[str]) -> None:
        self._conn.execute(
            "UPDATE app_state SET current_book = ? WHERE id = 1",
            (book_id,),
        )
        self._conn.commit()

    def remove_book(self, book_id: str) -> None:
        row = self._conn.execute("SELECT path FROM books WHERE id = ?", (book_id,)).fetchone()
        if row is not None:
            path = Path(str(row[0])).resolve()
            root = (self.path.parent / "books").resolve()
            if path.parent == root:
                path.unlink(missing_ok=True)
        self._conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        self._conn.commit()

    def load_loaf(self) -> LoafRecord:
        row = self._conn.execute(
            """
            SELECT hidden, pay_mode, daily_amount, monthly_amount, unit, display,
                   work_start, work_end, lunch_start, lunch_end, x, y, look,
                   payday, board_x, board_y, board_w, board_h, loafed_day, loafed_seconds
            FROM loaf_state WHERE id = 1
            """
        ).fetchone()
        if row is None:
            return LoafRecord()
        (
            hidden,
            pay_mode,
            daily_amount,
            monthly_amount,
            unit,
            display,
            work_start,
            work_end,
            lunch_start,
            lunch_end,
            x,
            y,
            look,
            payday,
            board_x,
            board_y,
            board_w,
            board_h,
            loafed_day,
            loafed_seconds,
        ) = row
        mode = str(pay_mode or "daily")
        if mode not in ("daily", "monthly"):
            mode = "daily"
        return LoafRecord(
            hidden=bool(hidden),
            pay_mode=mode,
            daily_amount=str(daily_amount or "0"),
            monthly_amount=str(monthly_amount or "0"),
            unit=_currency(unit),
            display=_currency(display),
            work_start=_minute(work_start),
            work_end=_minute(work_end),
            lunch_start=_minute(lunch_start),
            lunch_end=_minute(lunch_end),
            origin=_origin(x, y),
            look=_skin_id(look),
            payday=_payday(payday),
            board=_board_rect(board_x, board_y, board_w, board_h),
            loafed_day=str(loafed_day or ""),
            loafed_seconds=max(0, int(loafed_seconds or 0)),
        )

    def save_loaf(self, record: LoafRecord) -> None:
        x, y = _pair(record.origin)
        board = record.board
        mode = record.pay_mode if record.pay_mode in ("daily", "monthly") else "daily"
        self._conn.execute(
            """
            INSERT INTO loaf_state(
                id, hidden, pay_mode, daily_amount, monthly_amount, unit, display,
                work_start, work_end, lunch_start, lunch_end, x, y, look, payday,
                board_x, board_y, board_w, board_h, loafed_day, loafed_seconds
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                hidden = excluded.hidden,
                pay_mode = excluded.pay_mode,
                daily_amount = excluded.daily_amount,
                monthly_amount = excluded.monthly_amount,
                unit = excluded.unit,
                display = excluded.display,
                work_start = excluded.work_start,
                work_end = excluded.work_end,
                lunch_start = excluded.lunch_start,
                lunch_end = excluded.lunch_end,
                x = excluded.x,
                y = excluded.y,
                look = excluded.look,
                payday = excluded.payday,
                board_x = excluded.board_x,
                board_y = excluded.board_y,
                board_w = excluded.board_w,
                board_h = excluded.board_h,
                loafed_day = excluded.loafed_day,
                loafed_seconds = excluded.loafed_seconds
            """,
            (
                1 if record.hidden else 0,
                mode,
                record.daily_amount,
                record.monthly_amount,
                _currency(record.unit),
                _currency(record.display),
                record.work_start,
                record.work_end,
                record.lunch_start,
                record.lunch_end,
                x,
                y,
                _skin_id(record.look),
                _payday(record.payday),
                None if board is None else board[0],
                None if board is None else board[1],
                None if board is None else board[2],
                None if board is None else board[3],
                str(record.loafed_day or ""),
                max(0, int(record.loafed_seconds or 0)),
            ),
        )
        self._conn.commit()

    def load_goods(self) -> tuple[Good, ...]:
        rows = self._conn.execute(
            "SELECT id, name, price, unit_label, shown FROM loaf_good ORDER BY place, id"
        ).fetchall()
        if not rows:
            self.save_goods(DEFAULT_GOODS)
            return DEFAULT_GOODS
        goods: list[Good] = []
        for key, name, price, unit_label, shown in rows:
            goods.append(
                Good(
                    str(key),
                    str(name),
                    _money_text(price),
                    str(unit_label),
                    bool(shown),
                )
            )
        if not any(item.shown for item in goods) and goods:
            goods[0] = Good(goods[0].key, goods[0].name, goods[0].price, goods[0].unit_label, True)
        return tuple(goods)

    def save_goods(self, goods: tuple[Good, ...]) -> None:
        self._conn.execute("DELETE FROM loaf_good")
        for index, item in enumerate(goods):
            self._conn.execute(
                """
                INSERT INTO loaf_good(id, name, price, unit_label, shown, place)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    item.key,
                    item.name,
                    format(item.price, "f"),
                    item.unit_label,
                    1 if item.shown else 0,
                    index,
                ),
            )
        self._conn.commit()

    def load_day_closes(self) -> dict[str, Decimal]:
        rows = self._conn.execute("SELECT day, amount FROM loaf_day")
        closes: dict[str, Decimal] = {}
        for day, amount in rows:
            closes[str(day)] = _money_text(amount)
        return closes

    def save_day_close(self, day: str, amount: Decimal) -> None:
        self._conn.execute(
            """
            INSERT INTO loaf_day(day, amount) VALUES (?, ?)
            ON CONFLICT(day) DO UPDATE SET amount = excluded.amount
            """,
            (day, format(amount, "f")),
        )
        self._conn.commit()

    def load_loaf_spans(self) -> dict[str, tuple[int, Decimal]]:
        rows = self._conn.execute("SELECT day, loaf_seconds, loaf_amount FROM loaf_day")
        spans: dict[str, tuple[int, Decimal]] = {}
        for day, seconds, amount in rows:
            spans[str(day)] = (max(0, int(seconds or 0)), _money_text(amount))
        return spans

    def save_loaf_span(self, day: str, seconds: int, amount: Decimal) -> None:
        self._conn.execute(
            """
            INSERT INTO loaf_day(day, amount, loaf_seconds, loaf_amount)
            VALUES (?, '0', ?, ?)
            ON CONFLICT(day) DO UPDATE SET
                loaf_seconds = excluded.loaf_seconds,
                loaf_amount = excluded.loaf_amount
            """,
            (day, max(0, int(seconds)), format(amount, "f")),
        )
        self._conn.commit()

    def clear_day_closes(self) -> None:
        self._conn.execute("DELETE FROM loaf_day")
        self._conn.commit()

    def load_skin(self) -> str:
        row = self._conn.execute("SELECT skin FROM ui_skin WHERE id = 1").fetchone()
        if row is None:
            return "plain"
        return _skin_id(row[0])

    def save_skin(self, skin_id: str) -> None:
        self._conn.execute(
            """
            INSERT INTO ui_skin(id, skin) VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET skin = excluded.skin
            """,
            (_skin_id(skin_id),),
        )
        self._conn.commit()

    def load_fx(self) -> tuple[str, dict[str, str]]:
        row = self._conn.execute(
            "SELECT attempted_on, rates_json FROM fx_cache WHERE id = 1"
        ).fetchone()
        if row is None:
            return "", {}
        attempted, raw = row
        try:
            parsed = json.loads(str(raw or "{}"))
        except json.JSONDecodeError:
            parsed = {}
        rates = {
            str(key): str(value)
            for key, value in parsed.items()
            if isinstance(parsed, dict)
        } if isinstance(parsed, dict) else {}
        return str(attempted or ""), rates

    def save_fx(self, attempted_on: str, rates: Optional[dict[str, str]]) -> None:
        current_day, current_rates = self.load_fx()
        stored = current_rates if rates is None else rates
        self._conn.execute(
            """
            INSERT INTO fx_cache(id, attempted_on, rates_json)
            VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                attempted_on = excluded.attempted_on,
                rates_json = excluded.rates_json
            """,
            (attempted_on or current_day, json.dumps(stored, ensure_ascii=False)),
        )
        self._conn.commit()

    def load_daily(self) -> Optional[DailyRecord]:
        row = self._conn.execute(
            """
            SELECT day, collected, queue, phase,
                   spell_mode, spell_cooldown, spell_mute, spell_tray,
                   spell_misses, spell_example_open
            FROM daily_state WHERE id = 1
            """
        ).fetchone()
        if row is None:
            return None
        (
            day,
            collected,
            queue,
            phase,
            spell_mode,
            spell_cooldown,
            spell_mute,
            spell_tray,
            spell_misses,
            spell_example_open,
        ) = row
        mode = str(spell_mode or "normal")
        if mode not in ("normal", "invite", "spelling"):
            mode = "normal"
        # 邀请不因上次挂着而恢复
        if mode == "invite":
            mode = "normal"
        return DailyRecord(
            day=str(day),
            collected=_words(collected),
            queue=_words(queue),
            phase=max(0, min(2, int(phase))),
            spell_mode=mode,
            spell_cooldown=max(0, min(2, int(spell_cooldown or 0))),
            spell_mute=bool(spell_mute),
            spell_tray=bool(spell_tray),
            spell_misses=max(0, min(MISS_LIMIT, int(spell_misses or 0))),
            spell_example_open=bool(spell_example_open),
        )

    def save_daily(self, record: DailyRecord) -> None:
        mode = record.spell_mode if record.spell_mode in ("normal", "invite", "spelling") else "normal"
        self._conn.execute(
            """
            INSERT INTO daily_state(
                id, day, collected, queue, phase,
                spell_mode, spell_cooldown, spell_mute, spell_tray,
                spell_misses, spell_example_open
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                day = excluded.day,
                collected = excluded.collected,
                queue = excluded.queue,
                phase = excluded.phase,
                spell_mode = excluded.spell_mode,
                spell_cooldown = excluded.spell_cooldown,
                spell_mute = excluded.spell_mute,
                spell_tray = excluded.spell_tray,
                spell_misses = excluded.spell_misses,
                spell_example_open = excluded.spell_example_open
            """,
            (
                record.day,
                json.dumps(list(record.collected), ensure_ascii=False),
                json.dumps(list(record.queue), ensure_ascii=False),
                record.phase,
                mode,
                max(0, min(2, int(record.spell_cooldown))),
                1 if record.spell_mute else 0,
                1 if record.spell_tray else 0,
                max(0, min(MISS_LIMIT, int(record.spell_misses))),
                1 if record.spell_example_open else 0,
            ),
        )
        self._conn.commit()

    def load_cloud(self) -> CloudSession:
        row = self._conn.execute(
            "SELECT email, token, api FROM cloud_session WHERE id = 1"
        ).fetchone()
        api = default_cloud_api()
        if row is None:
            return CloudSession(api=api)
        stored = str(row[2] or "").strip().rstrip("/")
        return CloudSession(
            email=str(row[0] or ""),
            token=str(row[1] or ""),
            api=stored or api,
        )

    def save_cloud(self, session: CloudSession) -> None:
        api = (session.api or default_cloud_api()).rstrip("/")
        self._conn.execute(
            """
            INSERT INTO cloud_session(id, email, token, api)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                email = excluded.email,
                token = excluded.token,
                api = excluded.api
            """,
            (session.email.strip().lower(), session.token, api),
        )
        self._conn.commit()

    def replace_learning(self, payload: dict) -> None:
        books = list(payload.get("books") or [])
        keep = {str(book["book_id"]) for book in books}
        folder = self.path.parent / "books"
        folder.mkdir(parents=True, exist_ok=True)
        existing = self.list_books()
        with self._conn:
            self._conn.execute("DELETE FROM progress")
            self._conn.executemany(
                "INSERT INTO progress(word, correct, reviews) VALUES (?, ?, ?)",
                [
                    (str(row["word"]), int(row["correct"]), int(row["reviews"]))
                    for row in payload.get("progress") or []
                ],
            )
            self._conn.execute("DELETE FROM slain")
            self._conn.executemany(
                "INSERT INTO slain(word, slain_at) VALUES (?, ?)",
                [
                    (str(row["word"]), int(row["slain_at"]))
                    for row in payload.get("slain") or []
                ],
            )
            for book in existing:
                if book.book_id not in keep:
                    path = Path(book.path).resolve()
                    root = folder.resolve()
                    if path.parent == root:
                        path.unlink(missing_ok=True)
                    self._conn.execute("DELETE FROM books WHERE id = ?", (book.book_id,))
            for book in books:
                book_id = str(book["book_id"])
                path = folder / f"{book_id}.txt"
                path.write_text(str(book.get("text") or ""), encoding="utf-8")
                offset = max(0, int(book.get("offset") or 0))
                imported_at = max(0, int(book.get("imported_at") or 0))
                self._conn.execute(
                    """
                    INSERT INTO books(id, title, path, imported_at, offset)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        path = excluded.path,
                        imported_at = excluded.imported_at,
                        offset = excluded.offset
                    """,
                    (
                        book_id,
                        str(book.get("title") or "未命名")[:200],
                        str(path),
                        imported_at,
                        offset,
                    ),
                )
            daily = payload.get("daily") or {}
            self._conn.execute(
                """
                INSERT INTO daily_state(
                    id, day, collected, queue, phase,
                    spell_mode, spell_cooldown, spell_mute, spell_tray,
                    spell_misses, spell_example_open
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    day = excluded.day,
                    collected = excluded.collected,
                    queue = excluded.queue,
                    phase = excluded.phase,
                    spell_mode = excluded.spell_mode,
                    spell_cooldown = excluded.spell_cooldown,
                    spell_mute = excluded.spell_mute,
                    spell_tray = excluded.spell_tray,
                    spell_misses = excluded.spell_misses,
                    spell_example_open = excluded.spell_example_open
                """,
                (
                    str(daily.get("day") or ""),
                    json.dumps(list(daily.get("collected") or []), ensure_ascii=False),
                    json.dumps(list(daily.get("queue") or []), ensure_ascii=False),
                    int(daily.get("phase") or 0),
                    str(daily.get("spell_mode") or "normal"),
                    int(daily.get("spell_cooldown") or 0),
                    1 if daily.get("spell_mute") else 0,
                    1 if daily.get("spell_tray") else 0,
                    int(daily.get("spell_misses") or 0),
                    1 if daily.get("spell_example_open") else 0,
                ),
            )
            current = self._conn.execute("SELECT id FROM app_state WHERE id = 1").fetchone()
            source = str(payload.get("active_source") or "ielts")
            word = payload.get("word")
            goal = int(payload.get("daily_goal") or 10)
            current_book = payload.get("current_book")
            if current is None:
                self._conn.execute(
                    """
                    INSERT INTO app_state(
                        id, hidden, active_source, slot1, floating, daily_goal,
                        style_preset, surface_id, button_preset, hide_hotkey,
                        current_book
                    )
                    VALUES (1, 0, ?, ?, 0, ?, 'light', 'word', 'light', ?, ?)
                    """,
                    (source, word, goal, DEFAULT_HIDE_HOTKEY, current_book),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE app_state SET
                        active_source = ?,
                        slot1 = ?,
                        daily_goal = ?,
                        current_book = ?
                    WHERE id = 1
                    """,
                    (source, word, goal, current_book),
                )


def _migrate_current(
    slot1: object,
    slot2: object,
    slot3: object,
    origin1: Optional[tuple[int, int]],
    origin2: Optional[tuple[int, int]],
    origin3: Optional[tuple[int, int]],
) -> tuple[Optional[str], Optional[tuple[int, int]]]:
    for slot, origin in ((_slot(slot1), origin1), (_slot(slot2), origin2), (_slot(slot3), origin3)):
        if slot:
            return slot, origin
    return None, None


def _slot(value: object) -> Optional[str]:
    if value is None:
        return None
    text = str(value)
    return text if text else None


def _origin(x: object, y: object) -> Optional[tuple[int, int]]:
    if x is None or y is None:
        return None
    return (int(x), int(y))


def _pair(origin: Optional[tuple[int, int]]) -> tuple[Optional[int], Optional[int]]:
    if origin is None:
        return (None, None)
    return (origin[0], origin[1])


def _stored_style(
    state: AppState,
) -> tuple[str, Optional[str], Optional[str], Optional[int], str, str]:
    preset = state.style_preset if state.style_preset in ("light", "dark", "custom", "chameleon") else "light"
    surface = _surface(state.surface_id)
    if preset == "chameleon":
        button = state.button_preset if state.button_preset in ("light", "dark") else "light"
        return preset, None, None, None, surface, button
    if preset in ("light", "dark"):
        return preset, None, None, None, surface, preset
    text = _hex_or_none(state.text_color)
    fill = _hex_or_none(state.fill_color)
    alpha = state.fill_alpha
    button = state.button_preset if state.button_preset in ("light", "dark") else "light"
    if text is None or fill is None or alpha is None:
        return "light", None, None, None, surface, "light"
    return "custom", text, fill, max(20, min(230, int(alpha))), surface, button


def _entry_fields(
    preset: object,
    text: object,
    button: object,
) -> tuple[str, Optional[str], str]:
    chosen = str(preset or "light")
    if chosen not in ("light", "dark", "custom"):
        chosen = "light"
    ink = _hex_or_none(text) if chosen == "custom" else None
    wash = str(button or "light")
    if wash not in ("light", "dark"):
        wash = "light"
    return chosen, ink, wash


def _look_fields(
    ink: object,
    px: object,
    font: object,
) -> tuple[Optional[str], Optional[int], Optional[str]]:
    color = _hex_or_none(ink)
    face = str(font) if font in ("sans", "serif", "mono") else None
    size: Optional[int] = None
    if px is not None and face is not None and color is not None:
        size = max(12, min(28, int(px)))
    elif color is None:
        return None, None, None
    else:
        face = None
        size = None
    return color, size, face


def _style_fields(
    style_preset: object,
    text_color: object,
    fill_color: object,
    fill_alpha: object,
    surface_id: object,
    button_preset: object,
) -> tuple[str, Optional[str], Optional[str], Optional[int], str, str]:
    return _stored_style(
        AppState(
            hidden=False,
            active_source="",
            word=None,
            style_preset=str(style_preset or "light"),
            text_color=_hex_or_none(text_color),
            fill_color=_hex_or_none(fill_color),
            fill_alpha=None if fill_alpha is None else int(fill_alpha),
            surface_id=_surface(surface_id),
            button_preset=str(button_preset or "light"),
        )
    )


def _surface(value: object) -> str:
    return "read" if str(value or "") == "read" else "word"


def _skin_id(value: object) -> str:
    text = str(value or "").strip()
    return text or "plain"


def _currency(value: object) -> str:
    text = str(value or "")
    return text if text in CURRENCIES else "CNY"


def _payday(value: object) -> Optional[int]:
    if value is None:
        return None
    day = int(value)
    if day < 1 or day > 31:
        return None
    return day


def _board_rect(
    x: object, y: object, w: object, h: object
) -> Optional[tuple[int, int, int, int]]:
    if x is None or y is None or w is None or h is None:
        return None
    width = int(w)
    height = int(h)
    if width < 200 or height < 200:
        return None
    return int(x), int(y), width, height


def _money_text(value: object) -> Decimal:
    try:
        amount = Decimal(str(value or "0"))
    except InvalidOperation:
        return Decimal(0)
    if amount < 0:
        return Decimal(0)
    return amount


def _minute(value: object) -> Optional[int]:
    if value is None:
        return None
    minute = int(value)
    if minute < 0 or minute >= 24 * 60:
        return None
    return minute


def _choice(value: object, allowed: tuple[str, ...], default: str) -> str:
    text = str(value or "")
    return text if text in allowed else default


def _hex_or_none(value: object) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if len(text) != 7 or not text.startswith("#"):
        return None
    try:
        int(text[1:], 16)
    except ValueError:
        return None
    return text.upper()


def _words(value: object) -> tuple[str, ...]:
    if not value:
        return ()
    data = json.loads(str(value))
    return tuple(str(item).casefold() for item in data if str(item))
