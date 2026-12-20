"""Sync and async VMArea clients over httpx, with retries on 429 and 503, typed errors and pagination."""
from __future__ import annotations

import asyncio
import time
from typing import Any, AsyncIterator, Callable, Iterator, Optional

import httpx

from . import _resources as r
from ._core import Config, parse, prepare, retry_delay, should_retry

Req = dict[str, Any]


class _Group:
    def __init__(self, c: Any) -> None:
        self._c = c


class _SyncSandboxes(_Group):
    def create(self, **kw: Any) -> Any: return self._c._do(r.create_sandbox(**kw))
    def get(self, sid: str) -> Any: return self._c._do(r.get_sandbox(sid))
    def list(self, **kw: Any) -> Any: return self._c._do(r.list_sandboxes(**kw))
    def iter(self, **kw: Any) -> Iterator[Any]: return self._c._iter(lambda cur: r.list_sandboxes(cursor=cur, **kw))
    def kill(self, sid: str, **kw: Any) -> Any: return self._c._do(r.kill_sandbox(sid, **kw))
    def pause(self, sid: str, **kw: Any) -> Any: return self._c._do(r.pause_sandbox(sid, **kw))
    def resume(self, sid: str, **kw: Any) -> Any: return self._c._do(r.resume_sandbox(sid, **kw))
    def exec(self, sid: str, cmd: str, **kw: Any) -> Any: return self._c._do(r.exec_sandbox(sid, cmd, **kw))
    def read_file(self, sid: str, path: str) -> bytes: return self._c._do(r.read_file(sid, path))
    def read_text(self, sid: str, path: str) -> str: return self.read_file(sid, path).decode()
    def write_file(self, sid: str, path: str, content: "bytes | str", **kw: Any) -> None:
        self._c._do(r.write_file(sid, path, content, **kw))
    def list_files(self, sid: str, path: str, depth: Optional[int] = None) -> Any: return self._c._do(r.list_files(sid, path, depth))
    def ports(self, sid: str) -> Any: return self._c._do(r.sandbox_ports(sid))
    def preview_url(self, sandbox: dict[str, Any], port: int) -> str: return r.preview_url(sandbox, port)


class _SyncCi(_Group):
    def list_jobs(self, **kw: Any) -> Any: return self._c._do(r.list_ci_jobs(**kw))
    def iter_jobs(self, **kw: Any) -> Iterator[Any]: return self._c._iter(lambda cur: r.list_ci_jobs(cursor=cur, **kw))
    def usage(self, **kw: Any) -> Any: return self._c._do(r.ci_usage(**kw))


class _SyncVms(_Group):
    def list(self, **kw: Any) -> Any: return self._c._do(r.list_vms(**kw))
    def iter(self, **kw: Any) -> Iterator[Any]: return self._c._iter(lambda cur: r.list_vms(cursor=cur, **kw))
    def get(self, vid: str) -> Any: return self._c._do(r.get_vm(vid))
    def create(self, **kw: Any) -> Any: return self._c._do(r.create_vm(**kw))
    def start(self, vid: str, **kw: Any) -> Any: return self._c._do(r.vm_action(vid, "start", **kw))
    def stop(self, vid: str, **kw: Any) -> Any: return self._c._do(r.vm_action(vid, "stop", **kw))
    def restart(self, vid: str, **kw: Any) -> Any: return self._c._do(r.vm_action(vid, "restart", **kw))


class _SyncBilling(_Group):
    def account(self) -> Any: return self._c._do(r.billing_account())
    def usage(self, **kw: Any) -> Any: return self._c._do(r.billing_usage(**kw))


class VMArea:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, max_retries: int = 3,
                 retry_base_delay: float = 0.5, transport: Optional[httpx.BaseTransport] = None,
                 timeout: float = 60.0) -> None:
        self._cfg = Config(api_key, base_url, max_retries, retry_base_delay)
        self._http = httpx.Client(transport=transport, timeout=timeout)
        self.sandboxes = _SyncSandboxes(self)
        self.ci = _SyncCi(self)
        self.vms = _SyncVms(self)
        self.billing = _SyncBilling(self)

    def _do(self, req: Req) -> Any:
        raw = req.pop("raw", False)
        path = req.pop("path")
        kw = prepare(self._cfg, req.pop("method"), path, params=req.get("params"), json=req.get("json"),
                     content=req.get("content"), idempotency_key=req.get("idempotency_key"),
                     idempotent_required=req.get("idempotent_required", False))
        for attempt in range(self._cfg.max_retries + 1):
            resp = self._http.request(**kw)
            if not should_retry(self._cfg, attempt, resp):
                return parse(resp, raw)
            time.sleep(retry_delay(self._cfg, attempt, resp))
        raise AssertionError("unreachable")

    def _iter(self, make: Callable[[Optional[str]], Req]) -> Iterator[Any]:
        cursor: Optional[str] = None
        while True:
            page = self._do(make(cursor))
            yield from page["data"]
            cursor = page.get("nextCursor")
            if not cursor:
                return

    def close(self) -> None: self._http.close()
    def __enter__(self) -> "VMArea": return self
    def __exit__(self, *a: Any) -> None: self.close()


class _AsyncSandboxes(_Group):
    async def create(self, **kw: Any) -> Any: return await self._c._do(r.create_sandbox(**kw))
    async def get(self, sid: str) -> Any: return await self._c._do(r.get_sandbox(sid))
    async def list(self, **kw: Any) -> Any: return await self._c._do(r.list_sandboxes(**kw))
    def iter(self, **kw: Any) -> AsyncIterator[Any]: return self._c._iter(lambda cur: r.list_sandboxes(cursor=cur, **kw))
    async def kill(self, sid: str, **kw: Any) -> Any: return await self._c._do(r.kill_sandbox(sid, **kw))
    async def pause(self, sid: str, **kw: Any) -> Any: return await self._c._do(r.pause_sandbox(sid, **kw))
    async def resume(self, sid: str, **kw: Any) -> Any: return await self._c._do(r.resume_sandbox(sid, **kw))
    async def exec(self, sid: str, cmd: str, **kw: Any) -> Any: return await self._c._do(r.exec_sandbox(sid, cmd, **kw))
    async def read_file(self, sid: str, path: str) -> bytes: return await self._c._do(r.read_file(sid, path))
    async def read_text(self, sid: str, path: str) -> str: return (await self.read_file(sid, path)).decode()
    async def write_file(self, sid: str, path: str, content: "bytes | str", **kw: Any) -> None:
        await self._c._do(r.write_file(sid, path, content, **kw))
    async def list_files(self, sid: str, path: str, depth: Optional[int] = None) -> Any:
        return await self._c._do(r.list_files(sid, path, depth))
    async def ports(self, sid: str) -> Any: return await self._c._do(r.sandbox_ports(sid))
    def preview_url(self, sandbox: dict[str, Any], port: int) -> str: return r.preview_url(sandbox, port)


class _AsyncCi(_Group):
    async def list_jobs(self, **kw: Any) -> Any: return await self._c._do(r.list_ci_jobs(**kw))
    def iter_jobs(self, **kw: Any) -> AsyncIterator[Any]: return self._c._iter(lambda cur: r.list_ci_jobs(cursor=cur, **kw))
    async def usage(self, **kw: Any) -> Any: return await self._c._do(r.ci_usage(**kw))


class _AsyncVms(_Group):
    async def list(self, **kw: Any) -> Any: return await self._c._do(r.list_vms(**kw))
    def iter(self, **kw: Any) -> AsyncIterator[Any]: return self._c._iter(lambda cur: r.list_vms(cursor=cur, **kw))
    async def get(self, vid: str) -> Any: return await self._c._do(r.get_vm(vid))
    async def create(self, **kw: Any) -> Any: return await self._c._do(r.create_vm(**kw))
    async def start(self, vid: str, **kw: Any) -> Any: return await self._c._do(r.vm_action(vid, "start", **kw))
    async def stop(self, vid: str, **kw: Any) -> Any: return await self._c._do(r.vm_action(vid, "stop", **kw))
    async def restart(self, vid: str, **kw: Any) -> Any: return await self._c._do(r.vm_action(vid, "restart", **kw))


class _AsyncBilling(_Group):
    async def account(self) -> Any: return await self._c._do(r.billing_account())
    async def usage(self, **kw: Any) -> Any: return await self._c._do(r.billing_usage(**kw))


class AsyncVMArea:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, max_retries: int = 3,
                 retry_base_delay: float = 0.5, transport: Optional[httpx.AsyncBaseTransport] = None,
                 timeout: float = 60.0) -> None:
        self._cfg = Config(api_key, base_url, max_retries, retry_base_delay)
        self._http = httpx.AsyncClient(transport=transport, timeout=timeout)
        self.sandboxes = _AsyncSandboxes(self)
        self.ci = _AsyncCi(self)
        self.vms = _AsyncVms(self)
        self.billing = _AsyncBilling(self)

    async def _do(self, req: Req) -> Any:
        raw = req.pop("raw", False)
        path = req.pop("path")
        kw = prepare(self._cfg, req.pop("method"), path, params=req.get("params"), json=req.get("json"),
                     content=req.get("content"), idempotency_key=req.get("idempotency_key"),
                     idempotent_required=req.get("idempotent_required", False))
        for attempt in range(self._cfg.max_retries + 1):
            resp = await self._http.request(**kw)
            if not should_retry(self._cfg, attempt, resp):
                return parse(resp, raw)
            await asyncio.sleep(retry_delay(self._cfg, attempt, resp))
        raise AssertionError("unreachable")

    async def _iter(self, make: Callable[[Optional[str]], Req]) -> AsyncIterator[Any]:
        cursor: Optional[str] = None
        while True:
            page = await self._do(make(cursor))
            for item in page["data"]:
                yield item
            cursor = page.get("nextCursor")
            if not cursor:
                return

    async def aclose(self) -> None: await self._http.aclose()
    async def __aenter__(self) -> "AsyncVMArea": return self
    async def __aexit__(self, *a: Any) -> None: await self.aclose()
