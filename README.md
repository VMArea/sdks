# VMArea SDKs

Official clients for the VMArea API (`https://api.vmarea.com/v1`): sandboxes, CI, servers and billing (read-only).

| Package | Path | Install |
|---|---|---|
| `@vmarea/sdk` (TypeScript) | `packages/typescript` | `npm i @vmarea/sdk` |
| `vmarea` (Python, sync and async) | `python` | `pip install vmarea` |

Create an API key in the dashboard and export it as `VMAREA_API_KEY`. Keys carry scopes (for example `sandboxes:write`, `vms:read`, `billing:read`).

## Quickstart

TypeScript (see `packages/typescript/README.md`):

```ts
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea(); // reads VMAREA_API_KEY
const sandbox = await vmarea.sandboxes.create({ template: "base", timeoutSeconds: 300 });
console.log((await vmarea.sandboxes.exec(sandbox.id, { cmd: "echo hello" })).stdout);
await vmarea.sandboxes.kill(sandbox.id);
```

Python (see `python/README.md`):

```python
from vmarea import VMArea

client = VMArea()
sandbox = client.sandboxes.create(template="base", timeout_seconds=300)
print(client.sandboxes.exec(sandbox["id"], "echo hello")["stdout"])
client.sandboxes.kill(sandbox["id"])
```

Both packages: typed errors with `code`, `status` and `requestId`; retries only when repeating a call is safe (reads, `rate_limited`, `503`, and network errors on writes that carry an `Idempotency-Key`, reused on every attempt); timeouts and cancellation; no secrets in logs or errors; pagination helpers. The README of each package lists the details, and every example in them is run against the real API code by `integration/readme-check.mjs` and `integration/readme_check.py`.

## Works with the E2B SDK

Set `E2B_DOMAIN=vmarea.app` and `E2B_API_KEY` to your VMArea key. `integration/compat/run.sh` installs the current official JavaScript and Python packages and runs their sandbox flows against the compatible endpoints. Create, connect, list, get, timeout, pause, resume and kill work. Custom template builds work through it on the Builder and Scale plans (the key needs `templates:write`). Named snapshots and publishing a template are not supported.

## Development

```sh
pnpm install
pnpm typecheck && pnpm lint && pnpm test && pnpm build      # TypeScript, no network needed
bash scripts/pack-check.sh                                  # installs the packed tarball into clean ESM, CJS and TS projects
cd python && pip install -e ".[dev]" && ruff check . && mypy src && pytest --ignore=tests/test_integration.py
```

`scripts/sync-spec.sh` copies the OpenAPI file and error catalogue from the control-plane repository and regenerates the types. `scripts/sync-spec.sh --check` fails when the pinned copy or the generated types drift; CI runs it. Python types and the async client are generated too (`python/scripts/gen_types.py --check`, `gen_async.py --check`).

Integration tests run against real control-plane code and need a `control-plane` checkout next to this repository and Docker:

```sh
integration/browser-stack.sh pnpm --filter @vmarea/sdk exec vitest run test/stack.integration.test.ts   # the control-plane browser stack, ports 4810-4813
integration/browser-stack.sh bash -c 'cd python && pytest tests/test_stack.py'
integration/run.sh pnpm --filter @vmarea/sdk test:integration   # a custom harness with fault injection (rate limits, 503s, slow creates)
```

Both scripts start the API, run your command and stop everything afterwards. They are not part of CI, because they need the control-plane repository.

The browser stack covers metadata filters, pause and resume, lifecycle settings, usage amounts, idempotency replay and binding, and spend caps (`test_stack`). The harness covers what needs injected faults or a second set of routes: authentication and scopes, exec, files, templates, VMs, retries after `503`, rate limits (`ratelimit.integration.test.ts`), timeouts and cancellation, the README examples (`readme-check.mjs`, `readme_check.py`) and the compatible SDKs (`compat/run.sh`).

## Releasing

See [RELEASING.md](RELEASING.md): the order of the three packages and the steps that need the owner.
