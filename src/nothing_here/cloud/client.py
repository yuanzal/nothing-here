"""Talk to the account API. Stdlib only."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Optional

DEFAULT_CLOUD_API = "http://127.0.0.1:8787"
_TIMEOUT = 12


class CloudError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def default_cloud_api() -> str:
    return (os.environ.get("NOTHING_HERE_API") or DEFAULT_CLOUD_API).rstrip("/")


def login(api: str, email: str, password: str) -> dict:
    return _json("POST", api, "/api/login", body={"email": email, "password": password})


def logout(api: str, token: str) -> None:
    try:
        _json("POST", api, "/api/logout", token=token)
    except CloudError:
        return


def me(api: str, token: str) -> dict:
    return _json("GET", api, "/api/me", token=token)


def push_snapshot(api: str, token: str, payload: dict) -> dict:
    return _json("PUT", api, "/api/snapshot", token=token, body=payload)


def pull_snapshot(api: str, token: str) -> dict:
    return _json("GET", api, "/api/snapshot", token=token)


def _json(
    method: str,
    api: str,
    path: str,
    token: str = "",
    body: Optional[dict] = None,
) -> dict:
    root = (api or default_cloud_api()).rstrip("/")
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(root + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise CloudError(_detail(exc), exc.code) from exc
    except urllib.error.URLError as exc:
        raise CloudError("连不上接口") from exc
    except TimeoutError as exc:
        raise CloudError("连不上接口") from exc
    except OSError as exc:
        raise CloudError("连不上接口") from exc
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CloudError("接口返回无法读") from exc
    if not isinstance(parsed, dict):
        raise CloudError("接口返回无法读")
    return parsed


def _detail(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read().decode("utf-8")
        parsed: Any = json.loads(raw) if raw else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        parsed = None
    detail = parsed.get("detail") if isinstance(parsed, dict) else None
    if isinstance(detail, str) and detail.strip():
        return detail
    if exc.code == 401:
        return "需要登录"
    if exc.code == 404:
        return "尚无云端副本"
    return "请求失败"
