"""Generates src/vmarea/async_client.py from the resource classes in client.py; `--check` fails when the file is stale."""
from __future__ import annotations

import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "vmarea"
HEADER = '''"""Async VMArea client. Generated from client.py by scripts/gen_async.py; do not edit by hand, `--check` in CI fails on drift."""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Callable, List, Mapping, Optional

import httpx

from . import _calls as calls
from . import types as t
from ._core import Call, backoff, parse, prepare, retryable, to_error
from .client import JSON, Bytes, _Base, _hide, _wrap_error
from .params import StartNow

'''

TAIL = '''

class AsyncVMArea(_Base):
    """Asynchronous client. Use as an async context manager, or await aclose()."""

    def __init__(self, api_key: Optional[str] = None, *, base_url: Optional[str] = None, max_retries: int = 2, retry_base_delay: float = 0.5,
                 retry_max_delay: float = 30.0, timeout: Optional[float] = None, headers: Optional[Mapping[str, str]] = None,
                 transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        super().__init__(api_key, base_url, max_retries, retry_base_delay, retry_max_delay, timeout, headers)
        self._http = httpx.AsyncClient(transport=transport)
        self.sandboxes = AsyncSandboxes(self)
        self.templates = AsyncTemplates(self)
        self.vms = AsyncVms(self)
        self.billing = AsyncBilling(self)
        self.ci = AsyncCi(self)
        self.account = AsyncAccount(self)

    async def _send(self, call: Call) -> Any:
        prep = prepare(self._cfg, call)
        for attempt in range(self._cfg.max_retries + 1):
            try:
                resp = await self._http.request(**prep.kwargs)
            except httpx.HTTPError as exc:
                if not prep.safe or attempt >= self._cfg.max_retries:
                    raise _wrap_error(exc) from None
                await asyncio.sleep(backoff(self._cfg, attempt, None) or 0)
                continue
            if resp.is_success:
                return parse(resp, call.response)
            error = to_error(resp)
            code = None if error.code == "unknown_error" else error.code
            if not retryable(error.status, code, prep.read, prep.keyed) or attempt >= self._cfg.max_retries:
                raise error
            wait = backoff(self._cfg, attempt, error.retry_after_seconds)
            if wait is None:
                raise error
            await asyncio.sleep(wait)
        raise AssertionError("unreachable")

    async def _iter(self, make: Callable[[Optional[str]], Call]) -> AsyncIterator[Any]:
        cursor: Optional[str] = None
        while True:
            page = await self._send(make(cursor))
            for item in page["data"]:
                yield item
            cursor = page.get("nextCursor")
            if not cursor:
                return

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> AsyncVMArea:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
'''


def transform(text: str) -> str:
    start = text.index("class Sandboxes(_Group):")
    end = text.index("class VMArea(_Base):")
    body = text[start:end]
    body = body.replace("_Group", "_AGroup").replace('"VMArea"', "AsyncVMArea")
    body = re.sub(r"^class (\w+)\(_AGroup\)", r"class Async\1(_AGroup)", body, flags=re.M)
    body = body.replace("Iterator[", "AsyncIterator[")
    body = body.replace("self._c._send(", "await self._c._send(")
    body = body.replace("return self.update(", "return await self.update(")
    body = body.replace("self.read_file(sandbox_id, path, timeout=timeout).decode()", "(await self.read_file(sandbox_id, path, timeout=timeout)).decode()")
    # A method is async when its body awaits; split on method boundaries.
    parts = re.split(r"(?m)^(    def \w+\()", body)
    out = [parts[0]]
    for i in range(1, len(parts), 2):
        head, rest = parts[i], parts[i + 1]
        method_body = rest.split("\n\n    def ")[0].split("\n\n\nclass ")[0]
        out.append(("    async def " + head[len("    def "):]) if "await " in method_body else head)
        out.append(rest)
    body = "".join(out)
    return HEADER + "\nclass _AGroup:\n    def __init__(self, client: AsyncVMArea) -> None:\n        self._c = client\n\n\n" + body.rstrip() + "\n" + TAIL


def main() -> int:
    text = transform((SRC / "client.py").read_text())
    target = SRC / "async_client.py"
    if "--check" in sys.argv:
        if not target.exists() or target.read_text() != text:
            print("async_client.py is stale: run python/scripts/gen_async.py", file=sys.stderr)
            return 1
        print("async client in sync")
        return 0
    target.write_text(text)
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
