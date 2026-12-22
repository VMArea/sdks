"""Fixtures: a shared real-API harness and a spec validator that records response mismatches."""
from __future__ import annotations

from typing import Iterator

import httpx
import pytest

from . import harness as h
from .helpers import find_operation, schema_errors


@pytest.fixture(scope="session")
def api() -> Iterator[h.Harness]:
    if not h.available():
        pytest.skip("real-API harness not available: set VMAREA_TEST_ENV or CONTROL_PLANE_DIR")
    handle = h.start()
    yield handle
    handle.stop()


@pytest.fixture(scope="session")
def spec_problems() -> list[str]:
    return []


class Validating(httpx.BaseTransport):
    """Wraps the real transport and checks every JSON success response against the spec."""

    def __init__(self, problems: list[str]) -> None:
        self.inner = httpx.HTTPTransport()
        self.problems = problems

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        resp = self.inner.handle_request(request)
        resp.read()
        if resp.is_success and resp.status_code != 204 and "json" in resp.headers.get("content-type", ""):
            path = request.url.raw_path.decode().split("?")[0]
            found = find_operation(request.method, path)
            if not found:
                self.problems.append(f"{request.method} {path}: not in spec")
            else:
                template, op = found
                content = op["responses"].get(str(resp.status_code), {}).get("content")
                if not content:
                    self.problems.append(f"{request.method} {template}: status {resp.status_code} not documented")
                else:
                    for e in schema_errors(content["application/json"]["schema"], resp.json()):
                        self.problems.append(f"{request.method} {template} {resp.status_code}: {e}")
        return resp

    def close(self) -> None:
        self.inner.close()


@pytest.fixture(scope="session")
def make_client(api: h.Harness, spec_problems: list[str]):  # type: ignore[no-untyped-def]
    from vmarea import VMArea

    def make(api_key: str | None = None, **kw):  # type: ignore[no-untyped-def]
        return VMArea(api_key or api.new_org()["apiKey"], base_url=api.api_url, transport=Validating(spec_problems), **kw)

    return make
