# vmarea

Python client for the VMArea API: sandboxes, Cloud VMs, CI and billing. Python 3.10 or later, sync and async, one dependency (`httpx`), fully typed.

```sh
pip install vmarea
```

Create an API key in the dashboard and export it as `VMAREA_API_KEY`. Keys carry scopes such as `sandboxes:write` and `billing:read`. A key never has more rights than its creator has now: after a change of role it loses the scopes the new role does not allow (`insufficient_scope`), and it stops working when the person leaves the organization.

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

Filter a list by metadata with `client.sandboxes.list(metadata={"team": "web"})`; a sandbox must match every pair. `pause` answers with status `pausing`, then `paused`. `resume` keeps the sandbox's lifetime unless you pass `timeout_seconds`. `update(sandbox_id, on_timeout="pause", auto_resume=True)` works while the sandbox is running; in any other state a change to either fails with `invalid_state` (409).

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
import time

from vmarea import VMArea

with VMArea() as client:
    account = client.billing.account()
    print(account["currency"], account["available"]["amountMinor"])  # minor units, as a string
    print(client.billing.spend_caps()["data"])  # [] until you set a cap
    plan = client.vms.plans()[0]
    image = client.vms.images()[0]
    created = client.vms.create(name="web-1", plan_code=plan["code"], location="de-germany", image_id=image["id"], password="a-long-unique-password-1")
    server = created["vm"]
    while server["status"] == "PROVISIONING":
        time.sleep(2)
        server = client.vms.get(server["id"])
    print(server["name"], server["status"])
    client.vms.stop(server["id"])
```

### Starting at once (personal accounts)

A personal account must agree before a paid service starts: the person ordering agrees that the service starts now and that they pay for the days used if they cancel within 14 days. Ask them, then pass `start_now`. The SDK never sends it by itself; business accounts send nothing. `vms.create` takes it for a new server, `vms.resize` for an upgrade while the subscription's `cancelUntil` is set.

```python
start_now = client.billing.status().get("startNow")  # {"applies": ..., "wordingVersion": ...}, on the new API version
consent = {"wordingVersion": start_now["wordingVersion"]} if start_now and start_now["applies"] and person_agreed else None
client.vms.create(**order, start_now=consent)
```

Without it the call raises `ConsentRequiredError`, with `reason` `start_now` and `wording_version`, and nothing is charged or created.

Money is a dict with a `currency` and a string: minor units (`amountMinor`) for posted amounts, or a decimal (`amount`) for rates and usage. The SDK never turns it into a float.

## Errors

All errors extend `vmarea.VMAreaError`. API errors extend `APIError` and carry `status`, `code`, `details`, `request_id` and `retry_after_seconds`. `reason` is `details["reason"]` when the API says why, for example which limit a `429 rate_limited` hit.

```python run
from vmarea import NotFoundError, VMArea

with VMArea() as client:
    try:
        client.sandboxes.get("does-not-exist")
    except NotFoundError as err:
        print("missing:", err.code, err.request_id)
```

Classes: `ValidationError` (400, 413, 422), `ConsentRequiredError` (422 `consent_required`), `AuthenticationError` (401), `PaymentRequiredError` (402), `PermissionDeniedError` (403), `NotFoundError` (404), `ConflictError` (409), `RateLimitError` (429), `ServerError` (5xx), `APIConnectionError`, `APITimeoutError` and `ConfigurationError`. Error codes are an open set: match the ones you handle and fall back to the class.

## Retries, idempotency and timeouts

The SDK retries only when repeating the call cannot do harm. A call that creates or changes something carries one `Idempotency-Key`, and every attempt of that call reuses it.

- A `429 rate_limited` retries for every call, because the request was refused before it ran. Other 429s, such as `concurrency_limit_reached`, do not.
- A `503` is a refusal that frees the key, so it retries for reads and for calls that carry a key.
- A network error or timeout retries for reads and for calls that carry a key. The API answers a repeated key with the first result.
- `GET` calls also retry on 408, 500, 502 and 504. A call with a key does not: the API replays a `500`, `502` or `504` for the same key for 24 hours, so repeating it cannot help. Check whether the change happened, then use a new key.
- `409 idempotency_in_progress` retries.
- `create`, `update`, `pause`, `resume`, `kill` and the VM calls generate a key. `exec`, `write_file` and `delete_file` use one only if you pass `idempotency_key=`, because the work may already have happened.
- `Retry-After` is respected; a wait longer than `retry_max_delay` (30 s) raises at once.
- The API remembers a key for 24 hours for a success and for `500`, `502` and `504`. A refusal (any 4xx, or `503`) is not stored: after a `402`, fix the cause and send the same key again. A key belongs to one method and path: the same key with a different body, or on another call, fails with `idempotency_key_reused` (422). A key is 1 to 255 characters.

```python
client = VMArea(max_retries=4, retry_base_delay=0.25, timeout=30.0)
client.sandboxes.create(idempotency_key="job-1234")  # safe to repeat
```

Every method takes `timeout=` (seconds). Defaults are 60 seconds, the command's own timeout plus 15 seconds for `exec`, and ten minutes for file transfers. A command that outlives its `timeout_seconds` returns `exitCode` 124.

## Works with the E2B SDK

Code written for the E2B SDK runs against VMArea by setting `E2B_DOMAIN=vmarea.app` and `E2B_API_KEY` to your VMArea key. This package does not need it.
