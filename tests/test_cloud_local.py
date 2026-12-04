from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nothing_here.cloud.client import CloudError, _detail, login
from nothing_here.input.hotkey import DEFAULT_HIDE_HOTKEY
from nothing_here.storage.db import AppState, CloudSession, DailyRecord, LoafRecord, Store
from nothing_here.storage.snapshot import apply_snapshot, pack_snapshot


class LearningSnapshotTests(unittest.TestCase):
    def test_pack_apply_overwrites_learning_keeps_loaf_and_style(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source = Store(Path(folder) / "a" / "study.db")
            source.save_state(
                AppState(
                    hidden=True,
                    active_source="cet4",
                    word="alpha",
                    origin=(8, 9),
                    floating=True,
                    daily_goal=12,
                    style_preset="dark",
                    hide_hotkey="ctrl+shift+s",
                    current_book=None,
                )
            )
            source.record("alpha", True)
            source.slay_word("beta")
            book = source.add_book("笔记", "第一章")
            source.set_book_offset(book.book_id, 2)
            source.save_state(
                AppState(
                    hidden=True,
                    active_source="cet4",
                    word="alpha",
                    origin=(8, 9),
                    floating=True,
                    daily_goal=12,
                    style_preset="dark",
                    hide_hotkey="ctrl+shift+s",
                    current_book=book.book_id,
                )
            )
            source.save_daily(
                DailyRecord(
                    day="2026-12-04",
                    collected=("alpha",),
                    queue=(),
                    phase=1,
                    spell_tray=True,
                )
            )
            source.save_loaf(LoafRecord(hidden=True, unit="JPY", daily_amount="100"))
            packed = pack_snapshot(source)
            source.close()

            dest = Store(Path(folder) / "b" / "study.db")
            dest.save_state(
                AppState(
                    hidden=False,
                    active_source="ielts",
                    word="gamma",
                    origin=(1, 2),
                    floating=False,
                    daily_goal=10,
                    style_preset="light",
                    hide_hotkey=DEFAULT_HIDE_HOTKEY,
                )
            )
            dest.record("gamma", True)
            dest.slay_word("delta")
            dest.add_book("旧书", "丢掉")
            dest.save_loaf(LoafRecord(hidden=False, unit="CNY", daily_amount="3"))
            dest.save_cloud(CloudSession(email="u@example.com", token="tok", api="http://127.0.0.1:8787"))
            apply_snapshot(dest, packed)

            state = dest.load_state()
            self.assertEqual(state.active_source, "cet4")
            self.assertEqual(state.word, "alpha")
            self.assertEqual(state.daily_goal, 12)
            self.assertEqual(state.origin, (1, 2))
            self.assertFalse(state.floating)
            self.assertEqual(state.style_preset, "light")
            self.assertEqual(state.hide_hotkey, DEFAULT_HIDE_HOTKEY)
            self.assertFalse(state.hidden)
            self.assertEqual(dest.all_progress()["alpha"], (1, 1))
            self.assertNotIn("gamma", dest.all_progress())
            self.assertEqual(dest.slain_words(), ("beta",))
            books = dest.list_books()
            self.assertEqual([item.title for item in books], ["笔记"])
            self.assertEqual(dest.read_book_text(books[0].book_id), "第一章")
            self.assertEqual(books[0].offset, 2)
            self.assertEqual(state.current_book, books[0].book_id)
            daily = dest.load_daily()
            assert daily is not None
            self.assertEqual(daily.collected, ("alpha",))
            self.assertTrue(daily.spell_tray)
            loaf = dest.load_loaf()
            self.assertEqual(loaf.unit, "CNY")
            self.assertEqual(loaf.daily_amount, "3")
            self.assertFalse(loaf.hidden)
            cloud = dest.load_cloud()
            self.assertEqual(cloud.email, "u@example.com")
            self.assertEqual(cloud.token, "tok")
            dest.close()

    def test_pack_matches_server_parse(self) -> None:
        from server.snapshot import parse_snapshot

        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "study.db")
            store.save_state(AppState(hidden=False, active_source="ielts", word="Alpha"))
            store.record("Alpha", False)
            parsed = parse_snapshot(pack_snapshot(store))
            self.assertEqual(parsed["word"], "Alpha")
            self.assertEqual(parsed["progress"][0]["word"], "alpha")
            store.close()


class CloudClientTests(unittest.TestCase):
    def test_login_reads_token(self) -> None:
        class _Resp:
            def read(self) -> bytes:
                return json.dumps({"token": "abc", "email": "a@b.com"}).encode("utf-8")

            def __enter__(self) -> "_Resp":
                return self

            def __exit__(self, *args: object) -> None:
                return None

        with patch("urllib.request.urlopen", return_value=_Resp()):
            data = login("http://127.0.0.1:8787", "a@b.com", "secret123")
        self.assertEqual(data["token"], "abc")

    def test_http_error_uses_detail(self) -> None:
        import urllib.error

        err = urllib.error.HTTPError(
            "http://127.0.0.1:8787/api/login",
            400,
            "Bad Request",
            hdrs=None,  # type: ignore[arg-type]
            fp=None,
        )
        err.read = lambda: json.dumps({"detail": "邮箱或密码不对"}).encode("utf-8")  # type: ignore[method-assign]
        self.assertEqual(_detail(err), "邮箱或密码不对")


if __name__ == "__main__":
    unittest.main()
