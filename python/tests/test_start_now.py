"""Consent to start at once: sent only when the caller passes it, and `consent_required` is a typed error with the wording version."""
from __future__ import annotations

import json

import httpx
import pytest

from vmarea import ConsentRequiredError, StartNow, ValidationError, VMArea

VERSION = "start-now-2027-01"
ORDER = {"name": "n", "plan_code": "p", "location": "de-germany", "image_id": "i"}


def client(response: httpx.Response, seen: list[httpx.Request]) -> VMArea:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return response

    return VMArea("k", transport=httpx.MockTransport(handle))


def test_is_never_added_by_the_sdk_and_is_sent_as_passed() -> None:
    seen: list[httpx.Request] = []
    vm = client(httpx.Response(202, json={}), seen).vms
    consent: StartNow = {"wordingVersion": VERSION}
    vm.create(**ORDER)
    vm.resize("v", plan_code="p2", confirm_restart=True)
    vm.create(**ORDER, start_now=consent)
    vm.resize("v", plan_code="p2", confirm_restart=True, start_now=consent)
    assert [json.loads(r.content).get("startNow") for r in seen] == [None, None, consent, consent]


@pytest.mark.parametrize(("details", "reason", "version"), [({"reason": "start_now", "wordingVersion": VERSION}, "start_now", VERSION), ({}, None, None)])
def test_consent_required_is_typed_and_not_retried(details: dict[str, str], reason: str | None, version: str | None) -> None:
    seen: list[httpx.Request] = []
    body = {"error": {"code": "consent_required", "message": "Consent is needed.", "details": details, "requestId": "r"}}
    with pytest.raises(ConsentRequiredError) as caught:
        client(httpx.Response(422, json=body), seen).vms.create(**ORDER)
    assert isinstance(caught.value, ValidationError)
    assert (caught.value.reason, caught.value.wording_version) == (reason, version)
    assert len(seen) == 1
