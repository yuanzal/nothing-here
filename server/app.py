from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .snapshot import SnapshotError
from .store import CloudStore, StoreError

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = Path(os.environ.get("NOTHING_HERE_DB", ROOT / "server" / "data" / "cloud.db"))

app = FastAPI(title="Nothing Here", version="1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("NOTHING_HERE_CORS", "*").split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
_store = CloudStore(DATA)


class AuthBody(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


def _token(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="需要登录")
    return authorization.split(" ", 1)[1].strip()


def _account(authorization: str | None) -> dict:
    token = _token(authorization)
    account = _store.account_for(token)
    if account is None:
        raise HTTPException(status_code=401, detail="需要登录")
    return account


@app.post("/api/register")
def register(body: AuthBody) -> dict:
    try:
        token = _store.register(body.email, body.password)
    except StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"token": token, "email": body.email.strip().lower()}


@app.post("/api/login")
def login(body: AuthBody) -> dict:
    try:
        token = _store.login(body.email, body.password)
    except StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"token": token, "email": body.email.strip().lower()}


@app.get("/api/me")
def me(authorization: str | None = Header(default=None)) -> dict:
    account = _account(authorization)
    snap = _store.get_snapshot(int(account["id"]))
    return {
        "email": account["email"],
        "has_snapshot": snap is not None,
        "updated_at": None if snap is None else snap["updated_at"],
    }


@app.post("/api/logout")
def logout(authorization: str | None = Header(default=None)) -> dict:
    token = _token(authorization)
    _store.drop_session(token)
    return {"ok": True}


@app.put("/api/snapshot")
async def put_snapshot(request: Request, authorization: str | None = Header(default=None)) -> dict:
    account = _account(authorization)
    try:
        raw = await request.json()
        meta = _store.put_snapshot(int(account["id"]), raw)
    except SnapshotError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except StoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return meta


@app.get("/api/snapshot")
def get_snapshot(authorization: str | None = Header(default=None)) -> dict:
    account = _account(authorization)
    snap = _store.get_snapshot(int(account["id"]))
    if snap is None:
        raise HTTPException(status_code=404, detail="尚无云端副本")
    return snap


if SITE.is_dir():
    app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
