"""Shared request building, retry policy and response handling for the sync and async clients."""
from __future__ import annotations

import os
import random
import uuid
from typing import Any, Optional

import httpx

from .errors import error_from_response

DEFAULT_BASE_URL = "https://api.vmarea.com/v1"
VERSION = "0.1.0"


def new_idempotency_key() -> str:
    return str(uuid.uuid4())


class Config:
    def __init__(self, api_key: Optional[str], base_url: Optional[str], max_retries: int, base_delay: float,
                 max_delay: float = 30.0) -> None:
        key = api_key or os.environ.get("VMAREA_API_KEY")
        if not key:
            raise ValueError("VMArea API key missing: pass api_key or set VMAREA_API_KEY")
        self.base_url = (base_url or os.environ.get("VMAREA_API_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.headers = {"Authorization": f"Bearer {key}", "User-Agent": f"vmarea-python/{VERSION}"}
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay


def retry_delay(cfg: Config, attempt: int, resp: httpx.Response) -> float:
    ra = resp.headers.get("retry-after")
    if ra and ra.replace(".", "", 1).isdigit() and float(ra) > 0:
        return min(float(ra), cfg.max_delay)
    return min(cfg.base_delay * 2**attempt * (0.5 + random.random() / 2), cfg.max_delay)


def should_retry(cfg: Config, attempt: int, resp: httpx.Response) -> bool:
    return resp.status_code in (429, 503) and attempt < cfg.max_retries


def prepare(cfg: Config, method: str, path: str, *, params: Optional[dict[str, Any]] = None, json: Any = None,
            content: Optional[bytes] = None, idempotency_key: Optional[str] = None,
            idempotent_required: bool = False) -> dict[str, Any]:
    headers = dict(cfg.headers)
    key = idempotency_key or (new_idempotency_key() if idempotent_required else None)
    if key:
        headers["Idempotency-Key"] = key
    if content is not None:
        headers["Content-Type"] = "application/octet-stream"
    clean = {k: v for k, v in (params or {}).items() if v is not None}
    return {"method": method, "url": cfg.base_url + path, "params": clean, "json": json, "content": content,
            "headers": headers}


def parse(resp: httpx.Response, raw: bool = False) -> Any:
    if resp.status_code >= 400:
        try:
            body = resp.json()
        except ValueError:
            body = None
        raise error_from_response(resp.status_code, body, resp.headers)
    if resp.status_code == 204 or not resp.content:
        return None
    if raw:
        return resp.content
    return resp.json()


def camel(**kw: Any) -> dict[str, Any]:
    """Convert snake_case keyword names to the API's camelCase and drop None values."""
    out: dict[str, Any] = {}
    for k, v in kw.items():
        if v is None:
            continue
        head, *rest = k.split("_")
        out[head + "".join(p.title() for p in rest)] = v
    return out
