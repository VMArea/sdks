"""Runs the Python SDK (sync and async) over HTTP against the real control-plane code with the fake runtime; every response is validated against the spec."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from vmarea import (
    APITimeoutError,
    AsyncVMArea,
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PaymentRequiredError,
    PermissionDeniedError,
    ServerError,
    ValidationError,
)

pytestmark = pytest.mark.integration

KNOWN_API_MISMATCHES = {
    "POST /sandboxes/{sandboxId}/pause: status 200 not documented",
}
KNOWN_USAGE_MISMATCH = "GET /sandboxes/usage 200: rows/"


def test_auth_and_scopes(api: Any, make_client: Any) -> None:
    c = make_client()
    assert c.account.org()["id"]
    for key in ("vma_live_" + "a" * 32, "not-a-key"):
        with pytest.raises(AuthenticationError) as e:
            make_client(key).account.org()
        assert e.value.code == "unauthenticated" and e.value.request_id.startswith("req_") and key not in repr(e.value)
    ro = make_client(api.new_org(scopes=["sandboxes:read"])["apiKey"])
    ro.sandboxes.list()
    with pytest.raises(PermissionDeniedError) as e2:
        ro.sandboxes.create()
    assert e2.value.code == "insufficient_scope" and e2.value.details["requiredScope"] == "sandboxes:write"
    mine = c.sandboxes.create()
    other = make_client()
    with pytest.raises(NotFoundError) as e3:
        other.sandboxes.get(mine["id"])
    assert e3.value.code == "sandbox_not_found"
    c.sandboxes.kill(mine["id"])


def test_lifecycle_exec_files(make_client: Any) -> None:
    c = make_client()
    sb = c.sandboxes.create(template="base", timeout_seconds=600, metadata={"team": "alpha"})
    assert sb["status"] == "running" and sb["agentToken"] and sb["agentToken"] not in repr(sb)
    assert c.sandboxes.get(sb["id"])["metadata"] == {"team": "alpha"}
    assert sb["id"] in [s["id"] for s in c.sandboxes.iter()]
    assert c.sandboxes.list(metadata={"team": "alpha"})["data"][0]["id"] == sb["id"]
    assert c.sandboxes.list(metadata={"team": "beta"})["data"] == []
    assert c.sandboxes.exec(sb["id"], "echo hello")["stdout"] == "hello\n"
    bad = c.sandboxes.exec(sb["id"], "fail")
    assert (bad["exitCode"], bad["stderr"]) == (3, "boom")
    assert c.sandboxes.exec(sb["id"], "big")["truncated"] is True
    c.sandboxes.write_file(sb["id"], "/tmp/a.bin", bytes([0, 1, 255]))
    assert c.sandboxes.read_file(sb["id"], "/tmp/a.bin") == bytes([0, 1, 255])
    c.sandboxes.write_file(sb["id"], "/tmp/h.txt", "héllo")
    assert c.sandboxes.read_text(sb["id"], "/tmp/h.txt") == "héllo"
    assert "main.py" in [e["name"] for e in c.sandboxes.list_files(sb["id"], "/tmp")]
    c.sandboxes.delete_file(sb["id"], "/tmp/h.txt")
    with pytest.raises(ValidationError) as rel:
        c.sandboxes.read_file(sb["id"], "relative")
    assert rel.value.code == "invalid_request"
    with pytest.raises(ValidationError) as big:
        c.sandboxes.write_file(sb["id"], "/tmp/big", bytes(1024 * 1024 + 1))
    assert big.value.code == "payload_too_large" and big.value.status == 413
    assert {p["port"] for p in c.sandboxes.ports(sb["id"])} >= {8000, 3000}
    assert c.sandboxes.create_session(sb["id"])["agentToken"]
    updated = c.sandboxes.set_timeout(sb["id"], 900)
    assert time.time() < time.mktime(time.strptime(updated["endsAt"][:19], "%Y-%m-%dT%H:%M:%S")) + 3600 * 24
    assert c.sandboxes.pause(sb["id"])["status"] in ("paused", "pausing")
    with pytest.raises(ConflictError) as paused:
        c.sandboxes.exec(sb["id"], "echo hi")
    assert paused.value.code == "invalid_state" and paused.value.details["state"] == "paused"
    assert c.sandboxes.resume(sb["id"], timeout_seconds=300)["status"] == "running"
    c.sandboxes.kill(sb["id"])
    assert c.sandboxes.get(sb["id"])["status"] == "killed"
    usage = c.sandboxes.usage(from_="2026-12-01T00:00:00Z", to=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 60)), group_by="sandbox")
    assert usage["rows"] and usage["currency"] == "USD"


def test_validation_templates_billing_vms(make_client: Any) -> None:
    c = make_client()
    with pytest.raises(ValidationError) as e:
        c.sandboxes.create(vcpu=99)
    assert e.value.code == "invalid_request" and e.value.details["field"] == "vcpu"
    with pytest.raises(NotFoundError) as e2:
        c.sandboxes.create(template="nope")
    assert e2.value.code == "template_not_found"
    assert "base" in [t["name"] for t in c.templates.list()]
    assert c.templates.get("tpl_base")["builds"]
    acct = c.billing.account()
    assert acct["available"]["amountMinor"] == "100000" and c.billing.status()["state"] == "OK"
    assert c.billing.usage()["currency"] == "USD"
    plans, images = c.vms.plans(), c.vms.images()
    assert "fra" in [loc["code"] for loc in c.vms.locations()]
    accepted = c.vms.create(name="py-1", plan_code=plans[0]["code"], location="fra", image_id=images[0]["id"], password="correct-horse-battery-1")
    vm_id = accepted["vm"]["id"]
    assert vm_id in [v["id"] for v in c.vms.iter()]
    c.vms.stop(vm_id)
    assert c.vms.get(vm_id)["status"] == "STOPPED"
    c.vms.start(vm_id)
    with pytest.raises(ValidationError) as wrong:
        c.vms.delete(vm_id, "wrong")
    assert wrong.value.code == "confirmation_required"
    c.vms.delete(vm_id, "py-1")
    assert c.vms.get(vm_id)["lifecycle"] == "RECENTLY_DELETED"


def test_unfunded_org_cannot_start(api: Any, make_client: Any) -> None:
    poor = make_client(api.new_org(fundMinor="0")["apiKey"])
    with pytest.raises(PaymentRequiredError) as e:
        poor.sandboxes.create()
    assert e.value.code in ("insufficient_balance", "billing_setup_required")


def test_retries_with_idempotency_over_the_wire(api: Any, make_client: Any) -> None:
    c = make_client(retry_base_delay=0.01)
    api.control("/runtime/fault", {"failures": 2, "code": "CAPACITY_UNAVAILABLE", "retryAfterSeconds": 0})
    sb = c.sandboxes.create()
    assert sb["status"] == "running"
    assert api.control("/runtime/stats")["createCalls"] == 3
    assert len(c.sandboxes.list()["data"]) == 1
    api.control("/runtime/fault", {"failures": 10, "code": "CAPACITY_UNAVAILABLE", "retryAfterSeconds": 0})
    d = make_client(max_retries=1, retry_base_delay=0.01)
    with pytest.raises(ServerError) as e:
        d.sandboxes.create()
    assert e.value.code == "capacity_unavailable" and e.value.retry_after_seconds is not None
    api.control("/runtime/fault", {})
    a = c.sandboxes.create(metadata={"k": "v"}, idempotency_key="py-same-1")
    b = c.sandboxes.create(metadata={"k": "v"}, idempotency_key="py-same-1")
    assert a["id"] == b["id"]
    with pytest.raises(ValidationError) as reused:
        c.sandboxes.create(metadata={"k": "other"}, idempotency_key="py-same-1")
    assert reused.value.code == "idempotency_key_reused" and reused.value.status == 422


def test_timeout_then_same_key_returns_the_single_sandbox(api: Any, make_client: Any) -> None:
    c = make_client(timeout=0.4, max_retries=0)
    api.control("/runtime/fault", {"delayMs": 1500})
    with pytest.raises(APITimeoutError):
        c.sandboxes.create(idempotency_key="py-slow-1")
    time.sleep(2.5)
    api.control("/runtime/fault", {})
    again = c.sandboxes.create(idempotency_key="py-slow-1", timeout=10)
    assert again["status"] == "running" and len(c.sandboxes.list()["data"]) == 1


async def test_async_client_and_cancellation(api: Any, make_client: Any) -> None:
    key = api.new_org()["apiKey"]
    async with AsyncVMArea(key, base_url=api.api_url) as c:
        sb = await c.sandboxes.create()
        assert (await c.sandboxes.exec(sb["id"], "echo async"))["stdout"] == "async\n"
        await c.sandboxes.write_file(sb["id"], "/tmp/x", "data")
        assert await c.sandboxes.read_text(sb["id"], "/tmp/x") == "data"
        assert sb["id"] in [s["id"] async for s in c.sandboxes.iter()]
        before = api.control("/agent/state")["aborted"]
        task = asyncio.create_task(c.sandboxes.exec(sb["id"], "hang-forever", timeout_seconds=60))
        await asyncio.sleep(0.4)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.sleep(0.6)
        assert api.control("/agent/state")["aborted"] == before + 1
        r = await c.sandboxes.exec(sb["id"], "hang-forever", timeout_seconds=1)
        assert r["exitCode"] == 124
        assert (await c.billing.account())["available"]["currency"] == "USD"


def test_every_response_matched_the_spec_except_known_api_bugs(spec_problems: list[str]) -> None:
    unexpected = [p for p in spec_problems if p not in KNOWN_API_MISMATCHES and not p.startswith(KNOWN_USAGE_MISMATCH)]
    assert unexpected == []
    for known in (*KNOWN_API_MISMATCHES, KNOWN_USAGE_MISMATCH):
        assert any(p.startswith(known) for p in spec_problems), f"{known!r} no longer happens: remove it from the known list"
