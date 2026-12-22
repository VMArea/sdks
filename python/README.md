# vmarea

Python client for the VMArea API: sandboxes, Cloud VMs, CI and billing. Python 3.10 or later, sync and async, one dependency (`httpx`), fully typed.

```sh
pip install vmarea
```

Create an API key in the dashboard and export it as `VMAREA_API_KEY`.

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

Responses are plain dicts with the API's camelCase keys, typed with `TypedDict`s in `vmarea.types`. `agentToken` and session tokens are readable but hidden from `repr` and logs.

## Async

```python run
import asyncio
from vmarea import AsyncVMArea

async def main() -> None:
    async with AsyncVMArea() as client:
        sandbox = await client.sandboxes.create(template="base")
        run = await client.sandboxes.exec(sandbox["id"], "echo hello")
        print(run["stdout"])
        async for item in client.sandboxes.iter():
            print(item["id"], item["status"])
        await client.sandboxes.kill(sandbox["id"])

asyncio.run(main())
```

`AsyncVMArea` has the same methods as `VMArea`. It is generated from the sync client, and a CI check fails if the two drift.

## Cloud VMs and billing

```python run
from vmarea import VMArea

with VMArea() as client:
    account = client.billing.account()
    print(account["currency"], account["available"]["amountMinor"])  # minor units, as a string
    plan = client.vms.plans()[0]
    image = client.vms.images()[0]
    created = client.vms.create(name="web-1", plan_code=plan["code"], location="fra", image_id=image["id"], password="a-long-unique-password-1")
    print(created["vm"]["name"], created["vm"]["status"])
    client.vms.stop(created["vm"]["id"])
```

Money is a string in minor units or a decimal string. The SDK never turns it into a float.

## Errors

All errors extend `vmarea.VMAreaError`. API errors extend `APIError` and carry `status`, `code`, `details`, `request_id` and `retry_after_seconds`.

```python run
from vmarea import NotFoundError, VMArea

with VMArea() as client:
    try:
        client.sandboxes.get("does-not-exist")
    except NotFoundError as err:
        print("missing:", err.code, err.request_id)
```

Classes: `ValidationError` (400, 413, 422), `AuthenticationError` (401), `PaymentRequiredError` (402), `PermissionDeniedError` (403), `NotFoundError` (404), `ConflictError` (409), `RateLimitError` (429), `ServerError` (5xx), `APIConnectionError`, `APITimeoutError` and `ConfigurationError`. Error codes are an open set: match the ones you handle and fall back to the class.

## Retries, idempotency and timeouts

- `GET` calls retry on network errors, 408, 500, 502, 503 and 504.
- A `429 rate_limited` retries for every call. Other 429s, such as `concurrency_limit_reached`, do not.
- Calls that change something retry on a network error or 5xx only with an `Idempotency-Key`. `create`, `pause`, `resume`, `kill` and the VM calls generate one. `exec`, `write_file` and `delete_file` use one only if you pass `idempotency_key=`, because the work may already have happened.
- `Retry-After` is respected; a wait longer than `retry_max_delay` (30 s) raises at once.
- The API remembers a key for 24 hours and stores client errors with it, so use a fresh key after fixing the cause of a `402` or `400`.

```python
client = VMArea(max_retries=4, retry_base_delay=0.25, timeout=30.0)
client.sandboxes.create(idempotency_key="job-1234")  # safe to repeat
```

Every method takes `timeout=` (seconds). Defaults are 60 seconds, the command's own timeout plus 15 seconds for `exec`, and ten minutes for file transfers. A command that outlives its `timeout_seconds` returns `exitCode` 124.

## Works with the E2B SDK

Code written for the E2B SDK runs against VMArea by setting `E2B_DOMAIN=vmarea.app` and `E2B_API_KEY` to your VMArea key. This package does not need it.

## Development

```sh
pip install -e ".[dev]"
ruff check . && mypy src && pytest --ignore=tests/test_integration.py
python scripts/gen_types.py --check && python scripts/gen_async.py --check
```
