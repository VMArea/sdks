"""Shared request building, retry policy and response handling for the sync and async clients."""
from __future__ import annotations

import os
import random
import uuid
from dataclasses import dataclass, field
from ipaddress import ip_address
from typing import Any, Mapping, Optional
from urllib.parse import quote, urlparse

import httpx

from .errors import APIError, ConfigurationError, error_from_response

DEFAULT_BASE_URL = "https://api.vmarea.com/v1"
DEFAULT_TIMEOUT = 60.0
VERSION = "0.1.1"
_LOCAL = {"localhost", "127.0.0.1", "::1"}


def new_idempotency_key() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class Call:
    """One API request described as data, so the sync and async clients run it the same way."""

    method: str
    path: str
    params: Optional[dict[str, Any]] = None
    json: Any = None
    content: Optional[bytes] = None
    idempotency: str = "none"  # "auto": generated when missing; "manual": only when passed; "none": never
    response: str = "json"  # "json", "bytes" or "none"
    default_timeout: Optional[float] = None
    idempotency_key: Optional[str] = None
    timeout: Optional[float] = None
    extra: dict[str, Any] = field(default_factory=dict)


class Config:
    """Validated client settings. The key is kept out of repr() and of every error."""

    def __init__(self, api_key: Optional[str], base_url: Optional[str], max_retries: int = 2, retry_base_delay: float = 0.5,
                 retry_max_delay: float = 30.0, timeout: Optional[float] = None, headers: Optional[Mapping[str, str]] = None) -> None:
        key = api_key or os.environ.get("VMAREA_API_KEY")
        if not key or not isinstance(key, str):
            raise ConfigurationError("VMArea API key missing: pass api_key or set VMAREA_API_KEY.")
        if any(ch <= " " or ch == "\x7f" for ch in key):
            raise ConfigurationError("The VMArea API key contains whitespace or control characters.")
        base = (base_url or os.environ.get("VMAREA_API_URL") or DEFAULT_BASE_URL).rstrip("/")
        parsed = urlparse(base)
        host = (parsed.hostname or "").lower()
        if not parsed.scheme or not host:
            raise ConfigurationError("base_url is not a valid URL.")
        local = host in _LOCAL or _is_loopback(host)
        if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
            raise ConfigurationError("base_url must use https (http is allowed for localhost only), so the API key is never sent in clear text.")
        if parsed.username or parsed.password:
            raise ConfigurationError("base_url must not contain credentials.")
        self._api_key = key
        self.base_url = base
        self.max_retries = max(0, max_retries)
        self.base_delay = retry_base_delay
        self.max_delay = retry_max_delay
        self.timeout = timeout
        self._headers = {k: v for k, v in (headers or {}).items() if k.lower() != "authorization"}

    def __repr__(self) -> str:
        return f"Config(base_url={self.base_url!r}, max_retries={self.max_retries})"

    def request_headers(self) -> dict[str, str]:
        h = dict(self._headers)
        h["Authorization"] = f"Bearer {self._api_key}"
        h["User-Agent"] = f"vmarea-python/{VERSION}"
        h.setdefault("Accept", "application/json")
        return h


def _is_loopback(host: str) -> bool:
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def retryable(status: int, code: Optional[str], read: bool, keyed: bool) -> bool:
    """The API's own retry rules. 429 and an in-progress key are always worth another try. A 503 is a refusal that frees the key, so it is
    retried on a read or a call with a key. Other 5xx on a call with a key are replayed by the server for 24 h, so repeating them cannot help;
    on a read they are retried."""
    if status == 429:
        return code in (None, "rate_limited")
    if status == 409:
        return code == "idempotency_in_progress"
    if status == 503:
        return read or keyed
    return read and status in (408, 500, 502, 504)


def backoff(cfg: Config, attempt: int, retry_after: Optional[float]) -> Optional[float]:
    """Seconds to wait before the next attempt, or None when the server asked for longer than we allow."""
    if retry_after is not None:
        return None if retry_after > cfg.max_delay else retry_after
    return random.random() * min(cfg.max_delay, cfg.base_delay * 2**attempt)


@dataclass(frozen=True)
class Prepared:
    kwargs: dict[str, Any]
    safe: bool
    read: bool
    keyed: bool
    timeout: float


def prepare(cfg: Config, call: Call) -> Prepared:
    key = call.idempotency_key
    if key is not None and not 1 <= len(key) <= 255:
        raise ConfigurationError("idempotency_key must be 1 to 255 characters.")
    mutating = call.method != "GET"
    if mutating and key is None and call.idempotency == "auto":
        key = new_idempotency_key()
    if not mutating or call.idempotency == "none":
        key = None
    headers = cfg.request_headers()
    if key:
        headers["Idempotency-Key"] = key
    if call.content is not None:
        headers["Content-Type"] = "application/octet-stream"
    params = {k: v for k, v in (call.params or {}).items() if v is not None}
    for k in [k for k, v in params.items() if isinstance(v, dict)]:
        pairs = "&".join(f"{quote(str(mk), safe='')}={quote(str(mv), safe='')}" for mk, mv in params.pop(k).items())
        if pairs:
            params[k] = pairs
    timeout = call.timeout if call.timeout is not None else cfg.timeout if cfg.timeout is not None else call.default_timeout or DEFAULT_TIMEOUT
    kwargs: dict[str, Any] = {"method": call.method, "url": cfg.base_url + call.path, "params": params, "headers": headers,
                              "timeout": httpx.Timeout(timeout)}
    if call.json is not None:
        kwargs["json"] = call.json
    if call.content is not None:
        kwargs["content"] = call.content
    return Prepared(kwargs, safe=not mutating or key is not None, read=not mutating, keyed=key is not None, timeout=timeout)


def to_error(resp: httpx.Response) -> APIError:
    try:
        body = resp.json()
    except ValueError:
        body = None
    return error_from_response(resp.status_code, body, resp.headers)


def parse(resp: httpx.Response, mode: str) -> Any:
    if mode == "none" or resp.status_code == 204:
        return None
    if mode == "bytes":
        return resp.content
    if not resp.content:
        return None
    try:
        return resp.json()
    except ValueError:
        from .errors import VMAreaError

        raise VMAreaError("The API returned a response that is not valid JSON.") from None


class SecretDict(dict):  # type: ignore[type-arg]
    """A dict whose repr hides token fields, so printing a sandbox or session does not leak them."""

    _SECRETS = ("agentToken", "trafficToken")

    def __repr__(self) -> str:
        return repr({k: ("***" if k in self._SECRETS and v else v) for k, v in self.items()})

    __str__ = __repr__
