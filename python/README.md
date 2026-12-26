<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/VMArea/sdks/main/.github/assets/banner-python-dark.png">
  <img src="https://raw.githubusercontent.com/VMArea/sdks/main/.github/assets/banner-python-light.png" alt="VMArea Python SDK" width="100%">
</picture>

# vmarea

[![CI](https://img.shields.io/github/actions/workflow/status/VMArea/sdks/ci.yml?branch=main&label=CI&style=flat-square&labelColor=0B0C0E)](https://github.com/VMArea/sdks/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/vmarea?label=pypi&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://pypi.org/project/vmarea/)
[![PyPI downloads per month](https://img.shields.io/pypi/dm/vmarea?label=downloads&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://pypi.org/project/vmarea/)
[![Supported Python versions](https://img.shields.io/pypi/pyversions/vmarea?label=python&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://pypi.org/project/vmarea/)
[![License: Apache 2.0](https://img.shields.io/github/license/VMArea/sdks?style=flat-square&labelColor=0B0C0E&color=C6F432)](https://github.com/VMArea/sdks/blob/main/LICENSE)

Python client for the [VMArea](https://vmarea.com) API: sandboxes, Cloud VMs, CI and billing. It is typed, has a sync and an async client, and depends only on `httpx`.

[Docs](https://docs.vmarea.com/en/sdks/python/) · [Dashboard](https://app.vmarea.com) · [Status](https://status.vmarea.com) · [Support](https://vmarea.com/en/contact/) · [Changelog](https://github.com/VMArea/sdks/blob/main/python/CHANGELOG.md)

## Install

```sh
pip install vmarea
```

Python 3.10 or later. [Create an API key](https://app.vmarea.com/api-keys) and set it as `VMAREA_API_KEY`. A key has [scopes](https://docs.vmarea.com/en/platform/api-keys/); this example needs `sandboxes:write`.

## Quickstart

```python run
from vmarea import VMArea

client = VMArea()  # reads VMAREA_API_KEY
sandbox = client.sandboxes.create(template="base", timeout_seconds=300)
run = client.sandboxes.exec(sandbox["id"], "echo hello")
print(run["exitCode"], run["stdout"])

client.sandboxes.write_file(sandbox["id"], "/tmp/notes.txt", "saved from the SDK")
print(client.sandboxes.read_text(sandbox["id"], "/tmp/notes.txt"))
print(client.sandboxes.preview_url(sandbox, 3000))
client.sandboxes.kill(sandbox["id"])
client.close()
```

Responses are dicts with the API's camelCase keys, typed with the `TypedDict`s in `vmarea.types`.

## Async

`AsyncVMArea` has the same methods.

```python run
import asyncio
from vmarea import AsyncVMArea

async def main() -> None:
    async with AsyncVMArea() as client:
        sandbox = await client.sandboxes.create(template="base")
        run = await client.sandboxes.exec(sandbox["id"], "echo hello")
        print(run["stdout"])
        await client.sandboxes.kill(sandbox["id"])

asyncio.run(main())
```

## Sandboxes

| Method | What it does |
|---|---|
| `create`, `get`, `list`, `iter` | Start a sandbox, read one, one page or all of them |
| `exec` | Run a command and collect its output |
| `read_file`, `read_text`, `write_file`, `delete_file`, `list_files` | Files, as text or bytes |
| `ports`, `preview_url` | Open ports and their public URLs |
| `update`, `set_timeout` | Change lifetime, metadata, network rules, `on_timeout` or `auto_resume` |
| `pause`, `resume`, `kill` | `kill` deletes the files |
| `limits`, `usage` | Limits of your plan, and cost |

A command that runs past its `timeout_seconds` is stopped and returns `exitCode` 124. It does not raise. `list(metadata={"team": "web"})` returns the sandboxes that match every pair.

## Cloud VMs, CI and billing

```python run
from vmarea import VMArea

with VMArea() as client:
    for plan in client.vms.plans():
        print(plan["code"], plan["vcpu"], plan["memoryMib"])
    for vm in client.vms.iter():
        print(vm["name"], vm["status"])
    account = client.billing.account()
    print(account["currency"], account["available"]["amountMinor"])  # minor units, as a string
```

`vms.create` orders a server and charges the first month:

```python run
import time

from vmarea import VMArea

with VMArea() as client:
    plan = client.vms.plans()[0]
    image = client.vms.images()[0]
    created = client.vms.create(
        name="web-1",
        plan_code=plan["code"],
        location="de-germany",  # or "united-states-ny"
        image_id=image["id"],
        password="a-long-unique-password-1",
    )
    server = created["vm"]
    while server["status"] == "PROVISIONING":
        time.sleep(2)
        server = client.vms.get(server["id"])
    print(server["name"], server["status"])
```

### Personal accounts

On a personal account, the person ordering has to agree that the service starts now and that they pay for the days used if they cancel within 14 days. Ask them, then pass `start_now`. The SDK never sends it by itself, and business accounts leave it out.

```python
start_now = client.billing.status().get("startNow")
if start_now and start_now["applies"] and person_agreed:
    order["start_now"] = {"wordingVersion": start_now["wordingVersion"]}
client.vms.create(**order)
```

Without it the call raises `ConsentRequiredError`, and nothing is charged or created. `vms.resize` takes it too, for an upgrade while the subscription's `cancelUntil` is set.

## Errors

Every error extends `vmarea.VMAreaError`. API errors extend `APIError` and carry `status`, `code`, `details` and `request_id`.

```python run
from vmarea import NotFoundError, VMArea

with VMArea() as client:
    try:
        client.sandboxes.get("does-not-exist")
    except NotFoundError as err:
        print("missing:", err.code, err.request_id)
```

| Class | When |
|---|---|
| `ValidationError` | 400, 413 and 422 |
| `ConsentRequiredError` | 422 `consent_required`, a `ValidationError` |
| `AuthenticationError` | 401 |
| `PaymentRequiredError` | 402, for example `insufficient_balance` |
| `PermissionDeniedError` | 403, for example `insufficient_scope` |
| `NotFoundError` | 404 |
| `ConflictError` | 409, for example `invalid_state` |
| `RateLimitError` | 429 |
| `ServerError` | 5xx |
| `APIConnectionError`, `APITimeoutError` | No response |
| `ConfigurationError` | A bad option, before anything is sent |

New error codes can appear. Handle the codes you know and use the class for the rest.

## Retries and timeouts

The SDK repeats a call only when that cannot do harm: reads, refused calls (`429 rate_limited`, `503`), and network errors on calls that carry an `Idempotency-Key`. Calls that create or change something get a key by themselves. `exec`, `write_file` and `delete_file` do not, because the work may already have happened; pass `idempotency_key` if repeating is fine.

```python
client = VMArea(max_retries=4, timeout=30.0)
client.sandboxes.create(idempotency_key="job-1234")  # safe to repeat
```

- Each attempt has 60 seconds by default, `exec` the command's own timeout plus 15 seconds, and file transfers ten minutes. Every method takes `timeout` in seconds.
- `GET` calls are also retried on 408, 500, 502 and 504. A call with a key is not, because the API gives the same answer to that key for 24 hours. Check whether the change happened, then use a new key.
- A `Retry-After` longer than `retry_max_delay` (30 seconds) raises at once.
- A key belongs to one method, path and body. Using it for something else fails with `idempotency_key_reused` (422).

## Support

Report bugs and ask questions in the [issues](https://github.com/VMArea/sdks/issues). For anything about your account, write to [hello@vmarea.com](mailto:hello@vmarea.com). Report security problems to [security@vmarea.com](mailto:security@vmarea.com), not in an issue.

The SDK is in beta until version 1.0.

## License

[Apache 2.0](https://github.com/VMArea/sdks/blob/main/LICENSE). Copyright 2026 RENEWBYTE LABS LTD.
