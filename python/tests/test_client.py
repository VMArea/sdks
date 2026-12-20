"""Unit tests (mock transport) and contract tests (Prism mock of the pinned spec) for the vmarea client."""
import os
import shutil
import subprocess
import time

import httpx
import pytest

from vmarea import AsyncVMArea, ConflictError, RateLimitError, VMArea, new_idempotency_key


def handler_factory(responses, seen):
    it = iter(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return next(it)

    return handler


def err(status, code, **headers):
    return httpx.Response(status, json={"error": {"code": code, "message": "m", "requestId": "req_1"}}, headers=headers)


def test_retry_then_success():
    seen = []
    t = httpx.MockTransport(handler_factory([err(429, "rate_limited", **{"retry-after": "0"}),
                                            httpx.Response(200, json={"data": [], "nextCursor": None})], seen))
    c = VMArea(api_key="k", base_url="http://t", transport=t, retry_base_delay=0.001)
    assert c.sandboxes.list()["data"] == []
    assert len(seen) == 2 and seen[0].headers["authorization"] == "Bearer k"


def test_typed_errors():
    t = httpx.MockTransport(lambda req: err(409, "invalid_state"))
    c = VMArea(api_key="k", base_url="http://t", transport=t)
    with pytest.raises(ConflictError) as e:
        c.sandboxes.exec("s", "ls")
    assert e.value.code == "invalid_state" and e.value.request_id == "req_1"


def test_rate_limit_gives_up():
    t = httpx.MockTransport(lambda req: err(429, "rate_limited", **{"retry-after": "0"}))
    c = VMArea(api_key="k", base_url="http://t", transport=t, max_retries=1)
    with pytest.raises(RateLimitError):
        c.vms.list()


def test_idempotency_and_pagination():
    seen = []
    pages = [httpx.Response(201, json={"id": "x"}),
             httpx.Response(200, json={"data": [1, 2], "nextCursor": "a"}),
             httpx.Response(200, json={"data": [3], "nextCursor": None})]
    c = VMArea(api_key="k", base_url="http://t", transport=httpx.MockTransport(handler_factory(pages, seen)))
    c.sandboxes.create(template="python", timeout_seconds=60)
    assert seen[0].headers["idempotency-key"] and b'"timeoutSeconds"' in seen[0].content
    assert list(c.vms.iter()) == [1, 2, 3]
    assert "cursor=a" in str(seen[2].url)
    assert new_idempotency_key() != new_idempotency_key()


async def test_async_client():
    t = httpx.MockTransport(lambda req: httpx.Response(200, json={"available": {"amountMinor": "5"}}))
    async with AsyncVMArea(api_key="k", base_url="http://t", transport=t) as c:
        assert (await c.billing.account())["available"]["amountMinor"] == "5"


PRISM = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "typescript", "node_modules", ".bin", "prism")
SPEC = os.path.join(os.path.dirname(__file__), "..", "..", "spec", "vmarea-api.yaml")


@pytest.fixture(scope="module")
def prism():
    if not shutil.which(PRISM) and not os.path.exists(PRISM):
        pytest.skip("prism not installed (run pnpm install)")
    p = subprocess.Popen([PRISM, "mock", "-p", "4011", SPEC], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(120):
        try:
            httpx.get("http://127.0.0.1:4011/")
            break
        except httpx.TransportError:
            time.sleep(0.5)
    yield "http://127.0.0.1:4011"
    p.terminate()


def test_contract(prism):
    c = VMArea(api_key="vma_live_x", base_url=prism)
    sb = c.sandboxes.list()["data"][0]
    assert "{port}" not in c.sandboxes.preview_url(sb, 8000)
    assert isinstance(c.sandboxes.exec(sb["id"], "echo 4")["exitCode"], int)
    assert c.sandboxes.list_files(sb["id"], "/home/user")["entries"]
    assert c.sandboxes.ports(sb["id"])["ports"]
    assert "data" in c.ci.list_jobs() and "data" in c.vms.list()
    assert "available" in c.billing.account()
