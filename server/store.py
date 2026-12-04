"""SQLite for accounts, sessions, and one snapshot per account."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from .snapshot import parse_snapshot

_PBKDF2_ROUNDS = 120_000


class StoreError(ValueError):
    pass


class CloudStore:
    def __init__(self, path: Optional[Path] = None) -> None:
        if path is None:
            folder = Path(__file__).resolve().parent / "data"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "cloud.db"
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._create()

    def close(self) -> None:
        self._conn.close()

    def register(self, email: str, password: str) -> str:
        with self._lock:
            email = _email(email)
            secret = _password(password)
            if self._account_id(email) is not None:
                raise StoreError("该邮箱已注册")
            hashed = _hash_password(secret)
            now = int(time.time())
            self._conn.execute(
                "INSERT INTO accounts(email, password_hash, created_at) VALUES (?, ?, ?)",
                (email, hashed, now),
            )
            self._conn.commit()
            return self.create_session(email, secret)

    def login(self, email: str, password: str) -> str:
        with self._lock:
            email = _email(email)
            secret = _password(password)
            row = self._conn.execute(
                "SELECT id, password_hash FROM accounts WHERE email = ?",
                (email,),
            ).fetchone()
            if row is None or not _check_password(secret, str(row[1])):
                raise StoreError("邮箱或密码不对")
            return self.create_session(email, secret)

    def create_session(self, email: str, password: str) -> str:
        del password
        with self._lock:
            account_id = self._account_id(_email(email))
            if account_id is None:
                raise StoreError("邮箱或密码不对")
            token = secrets.token_urlsafe(32)
            self._conn.execute(
                "INSERT INTO sessions(token, account_id, created_at) VALUES (?, ?, ?)",
                (token, account_id, int(time.time())),
            )
            self._conn.commit()
            return token

    def account_for(self, token: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT accounts.id, accounts.email
                FROM sessions JOIN accounts ON accounts.id = sessions.account_id
                WHERE sessions.token = ?
                """,
                (token,),
            ).fetchone()
            if row is None:
                return None
            return {"id": int(row[0]), "email": str(row[1])}

    def drop_session(self, token: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            self._conn.commit()

    def put_snapshot(self, account_id: int, raw: Any) -> dict:
        payload = parse_snapshot(raw)
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        now = int(time.time())
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO snapshots(account_id, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (account_id, encoded, now),
            )
            self._conn.commit()
        return {"updated_at": now, "has_snapshot": True}

    def get_snapshot(self, account_id: int) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload, updated_at FROM snapshots WHERE account_id = ?",
                (account_id,),
            ).fetchone()
        if row is None:
            return None
        return {"updated_at": int(row[1]), "snapshot": json.loads(str(row[0]))}

    def _account_id(self, email: str) -> Optional[int]:
        row = self._conn.execute("SELECT id FROM accounts WHERE email = ?", (email,)).fetchone()
        if row is None:
            return None
        return int(row[0])

    def _create(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                account_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS snapshots (
                account_id INTEGER PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            );
            """
        )
        self._conn.commit()


def _email(value: str) -> str:
    email = value.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1] or len(email) > 254:
        raise StoreError("邮箱无效")
    if " " in email:
        raise StoreError("邮箱无效")
    return email


def _password(value: str) -> str:
    if len(value) < 8 or len(value) > 128:
        raise StoreError("密码至少 8 个字符")
    return value


def _hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def _check_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2":
        return False
    try:
        rounds = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return secrets.compare_digest(digest, expected)
