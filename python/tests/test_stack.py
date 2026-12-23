"""Runs the Python SDK against the control-plane browser stack (real API, database, queues and billing; stub sandbox engine and cards). Needs VMAREA_STACK_ENV, written by integration/browser-stack.sh."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from vmarea import ConflictError, NotFoundError, PaymentRequiredError, ValidationError, VMArea

from .conftest import Validating

_FILE = os.environ.get("VMAREA_STACK_ENV")
pytestmark = pytest.mark.skipif(not _FILE, reason="set VMAREA_STACK_ENV (integration/browser-stack.sh does)")


@pytest.fixture(scope="module")
def stack() -> dict[str, Any]:
    assert _FILE
    return json.loads(Path(_FILE).read_text())


@pytest.fixture(scope="module")
def problems() -> list[str]:
    return []


def client(stack: dict[str, Any], problems: list[str], key: str | None = None) -> VMArea:
    return VMArea(key or stack["apiKey"], base_url=stack["apiUrl"], transport=Validating(problems))


def post(stack: dict[str, Any], path: str, body: dict[str, Any]) -> None:
    httpx.post(f"{stack['controlUrl']}/{path}", content=json.dumps(body)).raise_for_status()


def test_metadata_filter_is_one_string(stack: dict[str, Any], problems: list[str]) -> None:
    c = client(stack, problems)
    sb = c.sandboxes.create(template="base", metadata={"team": "web", "env": "a b&c"})
    assert sb["id"] in [s["id"] for s in c.sandboxes.list(metadata={"team": "web", "env": "a b&c"})["data"]]
    assert sb["id"] not in [s["id"] for s in c.sandboxes.list(metadata={"team": "web", "env": "other"})["data"]]
    c.sandboxes.kill(sb["id"])


def test_pause_resume_without_body_exec_and_kill(stack: dict[str, Any], problems: list[str]) -> None:
    c = client(stack, problems)
    sb = c.sandboxes.create(template="base", timeout_seconds=300)
    assert c.sandboxes.pause(sb["id"])["status"] in ("pausing", "paused")
    assert c.sandboxes.resume(sb["id"])["status"] == "running"
    assert c.sandboxes.exec(sb["id"], "echo hi")["stdout"] == "hi\n"
    c.sandboxes.kill(sb["id"])
    try:
        after: Any = c.sandboxes.get(sb["id"])
    except NotFoundError as e:
        assert e.code == "sandbox_not_found"
    else:
        assert after["status"] == "killed"
    assert sb["id"] not in [s["id"] for s in c.sandboxes.list()["data"]]


def test_usage_amounts_are_money_objects(stack: dict[str, Any], problems: list[str]) -> None:
    c = client(stack, problems)
    c.sandboxes.kill(c.sandboxes.create(template="base")["id"])
    usage = c.sandboxes.usage(from_="2026-12-01T00:00:00Z", to="2027-01-01T00:00:00Z", group_by="day")
    assert usage["total"]["currency"] == "USD" and isinstance(usage["total"]["amount"], str)
    assert usage["rows"][0]["amount"]["currency"] == "USD"


def test_same_key_replays_different_body_is_refused_and_a_402_frees_the_key(stack: dict[str, Any], problems: list[str]) -> None:
    c = client(stack, problems)
    first = c.sandboxes.create(template="base", idempotency_key="py-stack-replay")
    assert c.sandboxes.create(template="base", idempotency_key="py-stack-replay")["id"] == first["id"]
    with pytest.raises(ValidationError) as reused:
        c.sandboxes.create(template="code-interpreter", idempotency_key="py-stack-replay")
    assert reused.value.code == "idempotency_key_reused"
    c.sandboxes.kill(first["id"])

    bare = client(stack, problems, stack["bare"][1]["apiKey"])
    with pytest.raises(PaymentRequiredError) as refused:
        bare.sandboxes.create(template="base", idempotency_key="py-stack-card")
    assert refused.value.code == "card_verification_required"
    post(stack, "card", {"orgId": stack["bare"][1]["orgId"]})
    post(stack, "credit", {"orgId": stack["bare"][1]["orgId"], "minor": "5000"})
    created = bare.sandboxes.create(template="base", idempotency_key="py-stack-card")
    assert created["status"] == "running"
    bare.sandboxes.kill(created["id"])


def test_lifecycle_settings_change_on_a_running_sandbox_only(stack: dict[str, Any], problems: list[str]) -> None:
    c = client(stack, problems)
    sb = c.sandboxes.create(template="base")
    changed = c.sandboxes.update(sb["id"], on_timeout="pause", auto_resume=True)
    assert (changed["onTimeout"], changed["autoResume"]) == ("pause", True)
    c.sandboxes.pause(sb["id"])
    for _ in range(20):
        if c.sandboxes.get(sb["id"])["status"] == "paused":
            break
        time.sleep(0.5)
    with pytest.raises(ConflictError) as e:
        c.sandboxes.update(sb["id"], on_timeout="kill")
    assert e.value.code == "invalid_state"
    c.sandboxes.kill(sb["id"])


def test_an_idempotency_key_is_bound_to_method_and_path(stack: dict[str, Any], problems: list[str]) -> None:
    c = client(stack, problems)
    sb = c.sandboxes.create(template="base", idempotency_key="py-stack-path")
    with pytest.raises(ValidationError) as e:
        c.sandboxes.pause(sb["id"], idempotency_key="py-stack-path")
    assert e.value.code == "idempotency_key_reused"
    c.sandboxes.kill(sb["id"])


def test_spend_caps_are_a_data_list(stack: dict[str, Any], problems: list[str]) -> None:
    assert client(stack, problems).billing.spend_caps() == {"data": []}


def test_every_response_matched_the_spec(problems: list[str]) -> None:
    assert problems == []
