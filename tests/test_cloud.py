from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.snapshot import SnapshotError, parse_snapshot
from server.store import CloudStore, StoreError

try:
    from fastapi.testclient import TestClient

    from server import app as app_mod
except ImportError:  # desktop venv without server extras
    TestClient = None
    app_mod = None


def _snap(**kwargs: object) -> dict:
    base: dict[str, object] = {
        "version": 1,
        "active_source": "ielts",
        "daily_goal": 10,
        "current_book": None,
        "word": "alpha",
        "progress": [{"word": "Alpha", "correct": 1, "reviews": 2}],
        "slain": [{"word": "beta", "slain_at": 1}],
        "daily": {"day": "2026-12-04", "collected": ["alpha"], "queue": [], "phase": 0},
        "books": [],
    }
    base.update(kwargs)
    return base


class SnapshotTests(unittest.TestCase):
    def test_keeps_learning_fields_and_drops_unknown_book(self) -> None:
        parsed = parse_snapshot(_snap(current_book="missing"))
        self.assertEqual(parsed["word"], "alpha")
        self.assertEqual(parsed["progress"][0]["word"], "alpha")
        self.assertIsNone(parsed["current_book"])
        self.assertEqual(parsed["daily"]["spell_mode"], "normal")

    def test_rejects_too_many_books_and_huge_text(self) -> None:
        with self.assertRaises(SnapshotError):
            parse_snapshot(_snap(books=[{"book_id": f"b{i}", "title": "t", "text": "a"} for i in range(51)]))
        with self.assertRaises(SnapshotError):
            parse_snapshot(
                _snap(books=[{"book_id": "one", "title": "t", "text": "x" * (20 * 1024 * 1024 + 1)}])
            )


class CloudStoreTests(unittest.TestCase):
    def test_register_login_snapshot_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = CloudStore(Path(folder) / "cloud.db")
            token = store.register("A@B.COM", "secret123")
            account = store.account_for(token)
            assert account is not None
            self.assertEqual(account["email"], "a@b.com")
            with self.assertRaises(StoreError):
                store.register("a@b.com", "secret123")
            again = store.login("a@b.com", "secret123")
            self.assertIsNotNone(store.account_for(again))
            with self.assertRaises(StoreError):
                store.login("a@b.com", "wrongpass")
            store.put_snapshot(int(account["id"]), _snap(books=[{"book_id": "b1", "title": "书", "text": "正文"}]))
            loaded = store.get_snapshot(int(account["id"]))
            assert loaded is not None
            self.assertEqual(loaded["snapshot"]["books"][0]["title"], "书")
            store.drop_session(token)
            self.assertIsNone(store.account_for(token))
            store.close()


@unittest.skipIf(TestClient is None, "fastapi not installed")
class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._folder = tempfile.TemporaryDirectory()
        self._store = CloudStore(Path(self._folder.name) / "cloud.db")
        self._previous = app_mod._store
        app_mod._store = self._store
        self.client = TestClient(app_mod.app)

    def tearDown(self) -> None:
        app_mod._store = self._previous
        self._store.close()
        self._folder.cleanup()

    def test_register_me_snapshot_logout(self) -> None:
        created = self.client.post(
            "/api/register", json={"email": "u@example.com", "password": "secret123"}
        )
        self.assertEqual(created.status_code, 200)
        token = created.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        me = self.client.get("/api/me", headers=headers)
        self.assertEqual(me.json()["email"], "u@example.com")
        self.assertFalse(me.json()["has_snapshot"])
        put = self.client.put("/api/snapshot", headers=headers, json=_snap())
        self.assertTrue(put.json()["has_snapshot"])
        got = self.client.get("/api/snapshot", headers=headers)
        self.assertEqual(got.json()["snapshot"]["word"], "alpha")
        self.client.post("/api/logout", headers=headers)
        self.assertEqual(self.client.get("/api/me", headers=headers).status_code, 401)

    def test_duplicate_register_and_missing_auth(self) -> None:
        body = {"email": "dup@example.com", "password": "secret123"}
        self.assertEqual(self.client.post("/api/register", json=body).status_code, 200)
        again = self.client.post("/api/register", json=body)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Nothing Here", home.text)

    def test_desktop_pack_put_get_apply(self) -> None:
        from nothing_here.storage.db import AppState, Store
        from nothing_here.storage.snapshot import apply_snapshot, pack_snapshot

        local = Store(Path(self._folder.name) / "study.db")
        local.save_state(AppState(hidden=False, active_source="cet4", word="alpha", daily_goal=8))
        local.record("alpha", True)
        local.add_book("笔记", "正文")
        packed = pack_snapshot(local)
        created = self.client.post(
            "/api/register", json={"email": "desk@example.com", "password": "secret123"}
        )
        headers = {"Authorization": f"Bearer {created.json()['token']}"}
        put = self.client.put("/api/snapshot", headers=headers, json=packed)
        self.assertEqual(put.status_code, 200)
        got = self.client.get("/api/snapshot", headers=headers)
        other = Store(Path(self._folder.name) / "other.db")
        apply_snapshot(other, got.json())
        self.assertEqual(other.load_state().active_source, "cet4")
        self.assertEqual(other.all_progress()["alpha"], (1, 1))
        self.assertEqual(other.list_books()[0].title, "笔记")
        self.assertEqual(other.read_book_text(other.list_books()[0].book_id), "正文")
        local.close()
        other.close()


if __name__ == "__main__":
    unittest.main()
