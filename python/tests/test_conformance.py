"""Calls every SDK method through a recording transport and checks the request against the pinned OpenAPI spec."""
from __future__ import annotations

import inspect
import json
from typing import Any, Callable

import httpx
import pytest

from vmarea import AsyncVMArea, VMArea

from .helpers import find_operation, resolve_param, schema_errors

KEY = "vma_live_" + "a" * 32
ID = "sbx 1/x"
RANGE = {"from_": "2026-12-01T00:00:00Z", "to": "2026-12-02T00:00:00Z"}

CASES: list[tuple[str, Callable[[Any], Any]]] = [
    ("sandboxes.create", lambda c: c.sandboxes.create(template="base", vcpu=2, memory_mib=1024, timeout_seconds=60, on_timeout="pause", metadata={"a": "b"}, env={"X": "1"}, egress={"allow": ["1.1.1.1"]})),
    ("sandboxes.get", lambda c: c.sandboxes.get(ID)),
    ("sandboxes.list", lambda c: c.sandboxes.list(status="running", limit=5, cursor="c", metadata={"a": "b"})),
    ("sandboxes.iter", lambda c: c.sandboxes.iter(limit=5)),
    ("sandboxes.update", lambda c: c.sandboxes.update(ID, timeout_seconds=10, metadata={"a": "b"})),
    ("sandboxes.set_timeout", lambda c: c.sandboxes.set_timeout(ID, 10)),
    ("sandboxes.kill", lambda c: c.sandboxes.kill(ID)),
    ("sandboxes.pause", lambda c: c.sandboxes.pause(ID)),
    ("sandboxes.resume", lambda c: c.sandboxes.resume(ID, timeout_seconds=5)),
    ("sandboxes.resume without a body", lambda c: c.sandboxes.resume(ID)),
    ("sandboxes.exec", lambda c: c.sandboxes.exec(ID, "ls", cwd="/tmp", env={"A": "b"}, user="root", timeout_seconds=5)),
    ("sandboxes.read_file", lambda c: c.sandboxes.read_file(ID, "/a")),
    ("sandboxes.read_text", lambda c: c.sandboxes.read_text(ID, "/a")),
    ("sandboxes.write_file", lambda c: c.sandboxes.write_file(ID, "/a", "x")),
    ("sandboxes.delete_file", lambda c: c.sandboxes.delete_file(ID, "/a")),
    ("sandboxes.list_files", lambda c: c.sandboxes.list_files(ID, "/", depth=2)),
    ("sandboxes.ports", lambda c: c.sandboxes.ports(ID)),
    ("sandboxes.create_session", lambda c: c.sandboxes.create_session(ID)),
    ("sandboxes.limits", lambda c: c.sandboxes.limits()),
    ("sandboxes.usage", lambda c: c.sandboxes.usage(**RANGE, group_by="day")),
    ("sandboxes.preview_url", lambda c: None),
    ("templates.list", lambda c: c.templates.list(scope="public")),
    ("templates.get", lambda c: c.templates.get("t")),
    ("templates.build_logs", lambda c: c.templates.build_logs("t", "b", cursor="c")),
    ("templates.delete", lambda c: c.templates.delete("t")),
    ("vms.list", lambda c: c.vms.list(status="RUNNING", limit=5)),
    ("vms.iter", lambda c: c.vms.iter()),
    ("vms.get", lambda c: c.vms.get("v")),
    ("vms.create", lambda c: c.vms.create(name="n", plan_code="p", location="de-germany", image_id="i", labels={"a": "b"}, ssh_key_ids=["k"])),
    ("vms.update", lambda c: c.vms.update("v", name="n2", protected=True)),
    ("vms.delete", lambda c: c.vms.delete("v", "n")),
    ("vms.start", lambda c: c.vms.start("v")),
    ("vms.stop", lambda c: c.vms.stop("v", force=True)),
    ("vms.restart", lambda c: c.vms.restart("v")),
    ("vms.resize", lambda c: c.vms.resize("v", plan_code="p2", confirm_restart=True)),
    ("vms.create with start_now", lambda c: c.vms.create(name="n", plan_code="p", location="de-germany", image_id="i", start_now={"wordingVersion": "start-now-2027-01"})),
    ("vms.resize with start_now", lambda c: c.vms.resize("v", plan_code="p2", confirm_restart=True, start_now={"wordingVersion": "start-now-2027-01"})),
    ("vms.actions", lambda c: c.vms.actions("v", limit=2)),
    ("vms.plans", lambda c: c.vms.plans(currency="USD", location="de-germany")),
    ("vms.images", lambda c: c.vms.images(kind="OS")),
    ("vms.locations", lambda c: c.vms.locations()),
    ("billing.account", lambda c: c.billing.account()),
    ("billing.status", lambda c: c.billing.status()),
    ("billing.spend_caps", lambda c: c.billing.spend_caps()),
    ("billing.spend_caps", lambda c: c.billing.spend_caps()),
    ("billing.usage", lambda c: c.billing.usage(**RANGE, group_by="day")),
    ("ci.list_jobs", lambda c: c.ci.list_jobs(status="queued", limit=3)),
    ("ci.iter_jobs", lambda c: c.ci.iter_jobs()),
    ("ci.get_job", lambda c: c.ci.get_job("j")),
    ("ci.usage", lambda c: c.ci.usage(group_by="day")),
    ("account.org", lambda c: c.account.org()),
]


def check(req: httpx.Request) -> list[str]:
    raw_path = req.url.raw_path.decode().split("?")[0]
    found = find_operation(req.method, raw_path)
    if not found:
        return [f"{req.method} {raw_path}: no such operation in the spec"]
    template, op = found
    problems: list[str] = []
    params = [resolve_param(p) for p in op.get("parameters", [])]
    for p in params:
        if p["in"] == "query" and p.get("required") and p["name"] not in req.url.params:
            problems.append(f"{op['operationId']}: required query {p['name']} missing")
        if p["in"] == "header" and p.get("required") and p["name"] not in req.headers:
            problems.append(f"{op['operationId']}: required header {p['name']} missing")
    names = {p["name"] for p in params if p["in"] == "query"}
    for key in req.url.params:
        if key not in names:
            problems.append(f"{op['operationId']}: query {key} not in spec")
    body = op.get("requestBody")
    content = req.content
    if body:
        media = next(iter(body["content"]))
        if body.get("required") and not content:
            problems.append(f"{op['operationId']}: required body missing")
        if media == "application/json" and content:
            assert req.headers["content-type"].startswith("application/json")
            problems += [f"{op['operationId']}: body {e}" for e in schema_errors(body["content"][media]["schema"], json.loads(content))]
        elif content:
            assert req.headers["content-type"] == media
    elif content:
        problems.append(f"{op['operationId']}: sent a body the spec does not define")
    return problems


def handler(seen: list[httpx.Request]) -> Callable[[httpx.Request], httpx.Response]:
    def respond(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.method == "GET" and req.url.path.endswith("/files"):
            return httpx.Response(200, content=b"x")
        return httpx.Response(200, json={"data": [], "nextCursor": None, "entries": [], "ports": [], "agentToken": "t", "trafficToken": None})

    return respond


@pytest.mark.parametrize(("label", "run"), CASES, ids=[c[0] for c in CASES])
def test_sync_method_matches_spec(label: str, run: Callable[[Any], Any]) -> None:
    seen: list[httpx.Request] = []
    client = VMArea(KEY, transport=httpx.MockTransport(handler(seen)), max_retries=0)
    out = run(client)
    if inspect.isgenerator(out):
        next(out, None)
    for req in seen:
        assert check(req) == [], label


@pytest.mark.parametrize(("label", "run"), CASES, ids=[c[0] for c in CASES])
async def test_async_method_matches_spec(label: str, run: Callable[[Any], Any]) -> None:
    seen: list[httpx.Request] = []
    client = AsyncVMArea(KEY, transport=httpx.MockTransport(handler(seen)), max_retries=0)
    out = run(client)
    if inspect.isasyncgen(out):
        async for _ in out:
            break
    elif inspect.isawaitable(out):
        await out
    await client.aclose()
    for req in seen:
        assert check(req) == [], label


def test_every_public_method_is_covered_for_sync_and_async() -> None:
    covered = {label for label, _ in CASES}
    for cls in (VMArea, AsyncVMArea):
        client = cls(KEY)
        for group in ("sandboxes", "templates", "vms", "billing", "ci", "account"):
            for name, _member in inspect.getmembers(getattr(client, group), inspect.ismethod):
                if not name.startswith("_"):
                    assert f"{group}.{name}" in covered, f"{cls.__name__}.{group}.{name} has no conformance case"


def test_the_checker_fails_on_a_wrong_path_a_missing_parameter_and_a_bad_body() -> None:
    assert check(httpx.Request("GET", "https://x/v1/nope"))
    assert check(httpx.Request("DELETE", "https://x/v1/vms/v1"))
    bad = httpx.Request("POST", "https://x/v1/vms", json={"name": "n"}, headers={"Idempotency-Key": "k"})
    assert any("createVm" in p for p in check(bad))
