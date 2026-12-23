"""Unit tests for the core: retries and what is safe to repeat, idempotency keys, timeouts, error mapping, config and secrets."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Union

import httpx
import pytest

import vmarea
from vmarea import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncVMArea,
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
    ValidationError,
    VMArea,
    VMAreaError,
)

from .helpers import err

KEY = "vma_live_" + "S" * 32
Out = Union[httpx.Response, Exception]
OK_SB = {"id": "sbx1", "agentToken": "tok-secret"}
EXEC_OK = {"exitCode": 0, "stdout": "ok", "stderr": "", "truncated": False, "durationMs": 1}


def script(*outs: Out) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    items = list(outs)

    def handle(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        out = items[min(len(seen), len(items)) - 1]
        if isinstance(out, Exception):
            raise out
        return out

    return httpx.MockTransport(handle), seen


def client(*outs: Out, **kw: Any) -> tuple[VMArea, list[httpx.Request]]:
    transport, seen = script(*outs)
    kw.setdefault("max_retries", 3)
    kw.setdefault("retry_base_delay", 0.001)
    return VMArea(KEY, transport=transport, **kw), seen


def r(status: int, body: Any = None, **headers: str) -> httpx.Response:
    return httpx.Response(status, json=body if body is not None else {}, headers=headers)


class TestConfig:
    def test_requires_key_and_rejects_injection(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("VMAREA_API_KEY", raising=False)
        with pytest.raises(ConfigurationError):
            VMArea()
        for bad in ("a\nb", "a b", "a\x00b"):
            with pytest.raises(ConfigurationError):
                VMArea(bad)

    def test_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("VMAREA_API_KEY", "envkey")
        monkeypatch.setenv("VMAREA_API_URL", "https://example.test/v1/")
        transport, seen = script(r(200))
        VMArea(transport=transport).account.org()
        assert str(seen[0].url) == "https://example.test/v1/org"
        assert seen[0].headers["authorization"] == "Bearer envkey"

    def test_https_only_except_localhost(self) -> None:
        for bad in ("http://api.example.com/v1", "https://u:p@api.example.com/v1", "nonsense"):
            with pytest.raises(ConfigurationError):
                VMArea("k", base_url=bad)
        for ok in ("http://127.0.0.1:3000/v1", "http://localhost:3000/v1", "http://[::1]:3000/v1"):
            VMArea("k", base_url=ok)

    def test_headers_and_user_agent_and_authorization_override(self) -> None:
        c, seen = client(r(200), headers={"Authorization": "Bearer evil", "X-Extra": "1"})
        c.account.org()
        h = seen[0].headers
        assert h["authorization"] == f"Bearer {KEY}"
        assert h["user-agent"] == f"vmarea-python/{vmarea.__version__}"
        assert h["x-extra"] == "1"

    def test_key_never_in_repr_or_str(self) -> None:
        c, _ = client(r(200))
        for text in (repr(c), str(c), repr(c._cfg), repr(c.sandboxes)):
            assert KEY not in text


class TestIdempotency:
    def test_generated_for_create_and_reused_across_retries(self) -> None:
        c, seen = client(err(503, "capacity_unavailable", **{"retry-after": "0"}), err(503, "capacity_unavailable", **{"retry-after": "0"}), r(201, OK_SB))
        c.sandboxes.create()
        assert len(seen) == 3
        keys = {s.headers["idempotency-key"] for s in seen}
        assert len(keys) == 1

    def test_caller_key_and_validation(self) -> None:
        c, seen = client(r(201, OK_SB))
        c.sandboxes.create(idempotency_key="mine")
        assert seen[0].headers["idempotency-key"] == "mine"
        for bad in ("", "x" * 256):
            with pytest.raises(ConfigurationError):
                c.sandboxes.create(idempotency_key=bad)
        assert len(seen) == 1

    def test_none_for_exec_and_file_writes_unless_asked_never_for_get(self) -> None:
        c, seen = client(r(200, {"entries": []}))
        c.sandboxes.exec("s", "ls")
        c.sandboxes.write_file("s", "/a", "x")
        c.sandboxes.list_files("s", "/")
        c.sandboxes.exec("s", "ls", idempotency_key="k1")
        assert [s.headers.get("idempotency-key") for s in seen] == [None, None, None, "k1"]

    def test_vm_create_always_has_one(self) -> None:
        c, seen = client(r(202, {"vm": {}, "action": {}}))
        c.vms.create(name="a", plan_code="p", location="l", image_id="i")
        assert seen[0].headers["idempotency-key"]


class TestRetries:
    def test_429_rate_limited_retried_even_without_key(self) -> None:
        c, seen = client(err(429, "rate_limited", **{"retry-after": "0"}), r(200, EXEC_OK))
        assert c.sandboxes.exec("s", "ls")["stdout"] == "ok"
        assert len(seen) == 2

    def test_business_429_not_retried(self) -> None:
        c, seen = client(err(429, "concurrency_limit_reached"))
        with pytest.raises(RateLimitError):
            c.sandboxes.create()
        assert len(seen) == 1

    @pytest.mark.parametrize("out", [err(503, "maintenance"), err(500, "internal_error"), httpx.ConnectError("boom"), httpx.ReadTimeout("slow")])
    def test_exec_not_retried_without_key(self, out: Out) -> None:
        c, seen = client(out)
        with pytest.raises(VMAreaError):
            c.sandboxes.exec("s", "rm -rf x")
        assert len(seen) == 1

    def test_exec_retried_with_key(self) -> None:
        c, seen = client(httpx.ConnectError("x"), err(503, "maintenance", **{"retry-after": "0"}), r(200, EXEC_OK))
        assert c.sandboxes.exec("s", "ls", idempotency_key="k")["stdout"] == "ok"
        assert len(seen) == 3

    @pytest.mark.parametrize("status", [500, 502, 504])
    def test_keyed_write_not_repeated_after_replayed_5xx(self, status: int) -> None:
        c, seen = client(err(status, "internal_error"), r(201, OK_SB))
        with pytest.raises(ServerError):
            c.sandboxes.create()
        assert len(seen) == 1

    def test_keyed_write_retried_after_network_error_with_same_key(self) -> None:
        c, seen = client(httpx.ConnectError("x"), r(201, OK_SB))
        c.sandboxes.create()
        assert len(seen) == 2 and len({s.headers["idempotency-key"] for s in seen}) == 1

    def test_get_retried_on_5xx_and_network(self) -> None:
        c, seen = client(httpx.ConnectError("x"), err(502, "internal_error"), r(200, OK_SB))
        c.sandboxes.get("s")
        assert len(seen) == 3

    def test_idempotency_in_progress_retried(self) -> None:
        c, seen = client(err(409, "idempotency_in_progress", **{"retry-after": "0"}), r(201, OK_SB))
        c.sandboxes.create()
        assert len(seen) == 2

    @pytest.mark.parametrize(("status", "code"), [(400, "invalid_request"), (402, "insufficient_balance"), (404, "not_found"), (409, "vm_busy"), (422, "size_not_allowed")])
    def test_client_errors_not_retried(self, status: int, code: str) -> None:
        c, seen = client(err(status, code))
        with pytest.raises(APIError):
            c.vms.start("v")
        assert len(seen) == 1

    def test_gives_up_after_max_retries(self) -> None:
        c, seen = client(err(503, "maintenance", **{"retry-after": "0"}))
        with pytest.raises(ServerError):
            c.sandboxes.get("s")
        assert len(seen) == 4

    def test_long_retry_after_raises_immediately(self) -> None:
        c, seen = client(err(429, "rate_limited", **{"retry-after": "120"}))
        with pytest.raises(RateLimitError) as e:
            c.sandboxes.get("s")
        assert e.value.retry_after_seconds == 120
        assert len(seen) == 1

    def test_disabled(self) -> None:
        c, seen = client(err(503, "maintenance"), max_retries=0)
        with pytest.raises(ServerError):
            c.sandboxes.get("s")
        assert len(seen) == 1

    def test_same_body_every_attempt(self) -> None:
        c, seen = client(err(503, "maintenance", **{"retry-after": "0"}), err(503, "maintenance", **{"retry-after": "0"}), r(201, OK_SB))
        c.sandboxes.create(template="t", metadata={"a": "b"})
        assert {s.content for s in seen} == {seen[0].content}
        assert json.loads(seen[2].content) == {"template": "t", "metadata": {"a": "b"}}


class TestTimeouts:
    def test_timeout_maps_to_apitimeouterror(self) -> None:
        c, seen = client(httpx.ReadTimeout("slow"), max_retries=0)
        with pytest.raises(APITimeoutError):
            c.sandboxes.get("s")

    def test_network_error_maps_and_hides_the_cause_text(self) -> None:
        c, _ = client(httpx.ConnectError(f"failed for {KEY}"), max_retries=0)
        with pytest.raises(APIConnectionError) as e:
            c.sandboxes.get("s")
        assert KEY not in str(e.value)
        assert e.value.__cause__ is None

    def test_timeout_scaling_for_exec_and_files_unless_explicit(self) -> None:
        c, seen = client(r(200, EXEC_OK))
        c.sandboxes.exec("s", "x", timeout_seconds=120)
        c.sandboxes.exec("s", "x")
        c.sandboxes.get("s")
        c.sandboxes.read_file("s", "/a")
        explicit, seen2 = client(r(200, EXEC_OK), timeout=5)
        explicit.sandboxes.exec("s", "x", timeout_seconds=120)
        per_call, seen3 = client(r(200, EXEC_OK))
        per_call.sandboxes.exec("s", "x", timeout=7)
        reads = [s.extensions["timeout"]["read"] for s in seen + seen2 + seen3]
        assert reads == [135.0, 75.0, 60.0, 600.0, 5, 7]


class TestErrors:
    @pytest.mark.parametrize(
        ("status", "code", "cls"),
        [(400, "invalid_request", ValidationError), (401, "unauthenticated", AuthenticationError), (402, "insufficient_balance", PaymentRequiredError),
         (403, "insufficient_scope", PermissionDeniedError), (404, "sandbox_not_found", NotFoundError), (409, "invalid_state", ConflictError),
         (413, "payload_too_large", ValidationError), (422, "size_not_allowed", ValidationError), (429, "concurrency_limit_reached", RateLimitError),
         (500, "internal_error", ServerError)],
    )
    def test_mapping(self, status: int, code: str, cls: type) -> None:
        body = {"error": {"code": code, "message": "Readable", "details": {"requiredScope": "x"}, "requestId": "req_1"}}
        c, _ = client(httpx.Response(status, json=body), max_retries=0)
        with pytest.raises(cls) as e:
            c.vms.start("v")
        err_ = e.value
        assert isinstance(err_, APIError) and isinstance(err_, VMAreaError)
        assert (err_.code, err_.status, str(err_), err_.request_id, err_.details) == (code, status, "Readable", "req_1", {"requiredScope": "x"})

    def test_unknown_code_and_non_json_body(self) -> None:
        c, _ = client(err(409, "brand_new_code"), max_retries=0)
        with pytest.raises(ConflictError) as e:
            c.vms.start("v")
        assert e.value.code == "brand_new_code"
        c2, _ = client(httpx.Response(502, text="<html>bad gateway</html>", headers={"x-request-id": "req_p"}), max_retries=0)
        with pytest.raises(ServerError) as e2:
            c2.vms.get("v")
        assert (e2.value.code, str(e2.value), e2.value.request_id) == ("unknown_error", "Request failed with status 502", "req_p")

    def test_retry_after_seconds_or_date(self) -> None:
        import email.utils
        import time

        c, _ = client(err(503, "maintenance", **{"retry-after": "7"}), max_retries=0)
        with pytest.raises(ServerError) as e:
            c.vms.get("v")
        assert e.value.retry_after_seconds == 7
        date = email.utils.formatdate(time.time() + 5, usegmt=True)
        c2, _ = client(err(503, "maintenance", **{"retry-after": date}), max_retries=0)
        with pytest.raises(ServerError) as e2:
            c2.vms.get("v")
        assert e2.value.retry_after_seconds is not None and 2 < e2.value.retry_after_seconds <= 5

    def test_repr_has_no_secrets(self) -> None:
        c, _ = client(err(401, "unauthenticated"), max_retries=0)
        with pytest.raises(AuthenticationError) as e:
            c.vms.get("v")
        assert KEY not in repr(e.value) and KEY not in str(e.value)

    def test_broken_success_body(self) -> None:
        c, _ = client(httpx.Response(200, text="not json"), max_retries=0)
        with pytest.raises(VMAreaError):
            c.vms.get("v")


class TestSecrets:
    def test_agent_token_hidden_from_repr_but_readable(self) -> None:
        c, _ = client(r(201, OK_SB))
        sb = c.sandboxes.create()
        assert sb["agentToken"] == "tok-secret"
        assert "tok-secret" not in repr(sb) and "tok-secret" not in str(sb) and "tok-secret" not in f"{sb}"

    def test_session_tokens_hidden(self) -> None:
        c, _ = client(r(200, {"agentUrl": "u", "agentToken": "a-secret", "trafficToken": "t-secret", "expiresAt": "x"}))
        assert "secret" not in repr(c.sandboxes.create_session("s"))


class TestRequests:
    def test_resume_sends_no_body_unless_a_timeout_is_given(self) -> None:
        c, seen = client(r(200, OK_SB))
        c.sandboxes.resume("s")
        c.sandboxes.resume("s", timeout_seconds=30)
        assert seen[0].content == b"" and "content-type" not in seen[0].headers
        assert json.loads(seen[1].content) == {"timeoutSeconds": 30}

    def test_ids_are_percent_encoded_and_metadata_filter_is_one_string(self) -> None:
        c, seen = client(r(200, {"data": [], "nextCursor": None}))
        c.sandboxes.get("a/b c")
        c.sandboxes.list(metadata={"team": "x y", "e&v": "a=b"}, limit=2)
        assert seen[0].url.raw_path.decode() == "/v1/sandboxes/a%2Fb%20c"
        assert seen[1].url.params["metadata"] == "team=x%20y&e%26v=a%3Db"

    def test_bytes_round_trip(self) -> None:
        c, seen = client(httpx.Response(204))
        c.sandboxes.write_file("s", "/a b.bin", bytes([0, 255, 1]))
        assert seen[0].content == bytes([0, 255, 1])
        assert seen[0].headers["content-type"] == "application/octet-stream"
        assert seen[0].url.params["path"] == "/a b.bin"
        c2, _ = client(httpx.Response(200, content=bytes([104, 105, 0])))
        assert c2.sandboxes.read_file("s", "/a") == b"hi\x00"
        c3, _ = client(httpx.Response(200, content=b"hi"))
        assert c3.sandboxes.read_text("s", "/a") == "hi"

    def test_pagination(self) -> None:
        pages = [r(200, {"data": [{"id": "a"}], "nextCursor": "p1"}), r(200, {"data": [{"id": "b"}], "nextCursor": "p2"}), r(200, {"data": [{"id": "c"}], "nextCursor": None})]
        c, seen = client(*pages)
        assert [s["id"] for s in c.sandboxes.iter()] == ["a", "b", "c"]
        assert [s.url.params.get("cursor") for s in seen] == [None, "p1", "p2"]

    def test_preview_url(self) -> None:
        c, _ = client(r(200))
        assert c.sandboxes.preview_url({"previewUrlTemplate": "https://{port}-sbx1.vmarea.app"}, 8000) == "https://8000-sbx1.vmarea.app"

    def test_context_manager_closes(self) -> None:
        transport, _ = script(r(200))
        with VMArea(KEY, transport=transport) as c:
            c.account.org()
        assert c._http.is_closed


class TestAsync:
    @staticmethod
    def make(*outs: Out, **kw: Any) -> tuple[AsyncVMArea, list[httpx.Request]]:
        transport, seen = script(*outs)
        kw.setdefault("max_retries", 3)
        kw.setdefault("retry_base_delay", 0.001)
        return AsyncVMArea(KEY, transport=transport, **kw), seen

    async def test_retries_and_key_reuse(self) -> None:
        c, seen = self.make(err(503, "maintenance", **{"retry-after": "0"}), r(201, OK_SB))
        sb = await c.sandboxes.create()
        assert sb["id"] == "sbx1" and len(seen) == 2
        assert len({s.headers["idempotency-key"] for s in seen}) == 1
        await c.aclose()

    async def test_exec_not_retried_without_key(self) -> None:
        c, seen = self.make(httpx.ConnectError("x"))
        with pytest.raises(APIConnectionError):
            await c.sandboxes.exec("s", "ls")
        assert len(seen) == 1

    async def test_errors_and_pagination(self) -> None:
        c, _ = self.make(err(404, "sandbox_not_found"), max_retries=0)
        with pytest.raises(NotFoundError):
            await c.sandboxes.get("x")
        c2, _ = self.make(r(200, {"data": [{"id": "a"}], "nextCursor": "p"}), r(200, {"data": [{"id": "b"}], "nextCursor": None}))
        assert [s["id"] async for s in c2.sandboxes.iter()] == ["a", "b"]

    async def test_cancellation_is_not_retried_and_propagates(self) -> None:
        calls = 0

        async def hang(req: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            await asyncio.sleep(30)
            return httpx.Response(200)

        c = AsyncVMArea(KEY, transport=httpx.MockTransport(hang))
        task = asyncio.create_task(c.sandboxes.get("s"))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert calls == 1

    async def test_repr_hides_key_and_context_manager(self) -> None:
        transport, _ = script(r(200))
        async with AsyncVMArea(KEY, transport=transport) as c:
            await c.account.org()
            assert KEY not in repr(c)
        assert c._http.is_closed

    async def test_sync_and_async_expose_the_same_methods(self) -> None:
        import inspect

        sync = VMArea(KEY)
        asy = AsyncVMArea(KEY)
        for group in ("sandboxes", "templates", "vms", "billing", "ci", "account"):
            a = {n for n, _ in inspect.getmembers(getattr(sync, group), inspect.ismethod) if not n.startswith("_")}
            b = {n for n, _ in inspect.getmembers(getattr(asy, group), inspect.ismethod) if not n.startswith("_")}
            assert a == b, group


def test_helpers_are_importable() -> None:
    assert isinstance(vmarea.new_idempotency_key(), str)
    _: Callable[..., Any] = vmarea.VMArea


def test_version_matches_pyproject() -> None:
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
    match = re.search(r'^version = "(.+)"$', text, re.M)
    assert match and match.group(1) == vmarea.__version__


class MockServer:
    """Like the API: one sandbox per Idempotency-Key; the first create answers only after `slow` seconds."""

    def __init__(self, slow: float) -> None:
        self.keys: list[str] = []
        self.made: dict[str, str] = {}
        running: set[str] = set()
        lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def reply(self, status: int, body: Any, **headers: str) -> None:
                data = json.dumps(body).encode()
                try:
                    self.send_response(status)
                    for name, value in {"content-type": "application/json", "content-length": str(len(data)), **headers}.items():
                        self.send_header(name, value)
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass

            def do_POST(self) -> None:
                self.rfile.read(int(self.headers.get("content-length") or 0))
                key = self.headers["idempotency-key"]
                with lock:
                    outer.keys.append(key)
                    first = len(outer.keys) == 1
                    done, busy = outer.made.get(key), key in running
                    if not done and not busy:
                        running.add(key)
                if done:
                    return self.reply(201, {"id": done})
                if busy:
                    return self.reply(409, {"error": {"code": "idempotency_in_progress", "message": "x"}}, **{"retry-after": "1"})
                if first:
                    time.sleep(slow)
                with lock:
                    outer.made[key] = f"sbx{len(outer.made) + 1}"
                    running.discard(key)
                self.reply(201, {"id": outer.made[key]})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class TestAgainstMockServer:
    def test_timed_out_create_is_retried_with_the_same_key_and_makes_one_sandbox(self) -> None:
        s = MockServer(0.5)
        try:
            with VMArea(KEY, base_url=s.url, timeout=0.3, max_retries=3, retry_base_delay=0.001) as c:
                assert c.sandboxes.create()["id"] == "sbx1"
            assert len(s.made) == 1 and len(s.keys) > 1 and len(set(s.keys)) == 1
        finally:
            s.close()

    async def test_async_timed_out_create_makes_one_sandbox(self) -> None:
        s = MockServer(0.5)
        try:
            async with AsyncVMArea(KEY, base_url=s.url, timeout=0.3, max_retries=3, retry_base_delay=0.001) as c:
                assert (await c.sandboxes.create())["id"] == "sbx1"
            assert len(s.made) == 1 and len(s.keys) > 1 and len(set(s.keys)) == 1
        finally:
            s.close()

    def test_separate_calls_never_share_a_key(self) -> None:
        s = MockServer(0)
        try:
            with VMArea(KEY, base_url=s.url) as c:
                for _ in range(3):
                    c.sandboxes.create()
            assert len(set(s.keys)) == 3 and len(s.made) == 3
        finally:
            s.close()


class TestRetryAfter:
    def test_sync_waits_as_long_as_the_server_asks(self, monkeypatch: pytest.MonkeyPatch) -> None:
        waits: list[float] = []
        monkeypatch.setattr(time, "sleep", waits.append)
        c, seen = client(err(429, "rate_limited", **{"retry-after": "3"}), r(200, OK_SB))
        c.sandboxes.get("s")
        assert waits == [3] and len(seen) == 2

    async def test_async_waits_as_long_as_the_server_asks(self, monkeypatch: pytest.MonkeyPatch) -> None:
        waits: list[float] = []

        async def record(seconds: float) -> None:
            waits.append(seconds)

        monkeypatch.setattr(asyncio, "sleep", record)
        c, seen = TestAsync.make(err(503, "maintenance", **{"retry-after": "3"}), r(200, OK_SB))
        await c.sandboxes.get("s")
        await c.aclose()
        assert waits == [3] and len(seen) == 2


class TestLifecycleAndReasons:
    def test_update_sends_on_timeout_and_auto_resume(self) -> None:
        c, seen = client(r(200, OK_SB), err(409, "invalid_state"))
        c.sandboxes.update("s", on_timeout="pause", auto_resume=True)
        assert seen[0].method == "PATCH" and json.loads(seen[0].content) == {"onTimeout": "pause", "autoResume": True}
        with pytest.raises(ConflictError):
            c.sandboxes.update("s", auto_resume=False)

    def test_reason(self) -> None:
        body = {"error": {"code": "rate_limited", "message": "x", "details": {"reason": "invitations_per_person"}}}
        c, _ = client(httpx.Response(429, json=body, headers={"retry-after": "3600"}))
        with pytest.raises(RateLimitError) as e:
            c.account.org()
        assert e.value.reason == "invitations_per_person"
        c2, _ = client(err(404, "not_found"))
        with pytest.raises(NotFoundError) as e2:
            c2.account.org()
        assert e2.value.reason is None
