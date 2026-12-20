# VMArea SDKs

Official clients for the VMArea API (`https://api.vmarea.com/v1`): sandboxes, CI, servers and billing (read-only).

| Package | Path | Install |
|---|---|---|
| `@vmarea/sdk` (TypeScript) | `packages/typescript` | `npm i @vmarea/sdk` |
| `vmarea` (Python, sync and async) | `python` | `pip install vmarea` |

Create an API key in the dashboard and export it as `VMAREA_API_KEY`. Keys carry scopes (for example `sandboxes:write`, `vms:read`, `billing:read`).

## Quickstart (TypeScript)

```ts
import { VMArea, VMAreaError } from "@vmarea/sdk";

const vmarea = new VMArea(); // reads VMAREA_API_KEY

const sb = await vmarea.sandboxes.create({ template: "python", timeoutSeconds: 300 });
const run = await vmarea.sandboxes.exec(sb.id, { cmd: "python -c 'print(2+2)'" });
console.log(run.stdout);
console.log(vmarea.sandboxes.previewUrl(sb, 8000));
await vmarea.sandboxes.kill(sb.id);

for await (const vm of vmarea.vms.iter()) console.log(vm.name, vm.status);
console.log((await vmarea.billing.account()).available);
```

## Quickstart (Python)

```python
from vmarea import VMArea

client = VMArea()
sb = client.sandboxes.create(template="python", timeout_seconds=300)
print(client.sandboxes.exec(sb["id"], "python -c 'print(2+2)'")["stdout"])
client.sandboxes.kill(sb["id"])
```

Use `AsyncVMArea` with `await` for the async client.

## Behaviour

- **Retries:** 429 and 503 are retried with exponential backoff and jitter, honouring `Retry-After` (3 retries by default; configurable or disabled).
- **Idempotency:** every create and power call sends an `Idempotency-Key`, generated for you or passed as `idempotencyKey` / `idempotency_key`. Reuse a key to safely repeat a request.
- **Errors:** failures raise typed errors (`RateLimitError`, `PaymentRequiredError`, `ConflictError`, ...) carrying `code`, `status`, `details` and `requestId`. Error codes are an open set; handle unknown codes by status.
- **Pagination:** `iter()` helpers follow `nextCursor` for you.

## Use your existing E2B SDK

Works with the E2B SDK: set `E2B_DOMAIN=vmarea.app` and `E2B_API_KEY` to your VMArea key.

## Development

```sh
pnpm install
pnpm typecheck && pnpm lint && pnpm test && pnpm build   # TypeScript
cd python && pip install -e ".[dev]" && ruff check . && mypy src && pytest
```

Contract tests run against a Prism mock of `spec/vmarea-api.yaml`. `scripts/sync-spec.sh` copies the pinned spec from the control plane and regenerates the types; `scripts/sync-spec.sh --check` fails on drift (CI runs it).
