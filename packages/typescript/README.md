# @vmarea/sdk

TypeScript client for the VMArea API: sandboxes, Cloud VMs, CI and billing. No runtime dependencies. Types come from the API's OpenAPI file.

- Node 20 or later. It only needs `fetch`, so it should also run on Bun, Deno and edge runtimes, but only Node is tested.
- ESM and CommonJS, with type declarations for both.
- Typed errors, safe retries, per-request timeouts and cancellation.

```sh
npm install @vmarea/sdk
```

Create an API key in the dashboard and export it as `VMAREA_API_KEY`. Keys carry scopes such as `sandboxes:write`, `vms:read` and `billing:read`; a call without the scope fails with `insufficient_scope`.

## Quickstart

```ts run
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea(); // reads VMAREA_API_KEY

const sandbox = await vmarea.sandboxes.create({ template: "base", timeoutSeconds: 300 });
const run = await vmarea.sandboxes.exec(sandbox.id, { cmd: "echo hello" });
console.log(run.exitCode, run.stdout);

await vmarea.sandboxes.writeFile(sandbox.id, "/tmp/notes.txt", "saved from the SDK");
console.log(await vmarea.sandboxes.readText(sandbox.id, "/tmp/notes.txt"));
console.log(vmarea.sandboxes.previewUrl(sandbox, 3000));

await vmarea.sandboxes.kill(sandbox.id);
```

## Sandboxes

| Method | What it does |
|---|---|
| `create(params)` | Start a sandbox. Billed per second while it runs. |
| `get(id)`, `list(query)`, `iter(query)` | Read one, one page, or every page. |
| `update(id, params)`, `setTimeout(id, seconds)` | Change lifetime, metadata or egress rules. |
| `pause(id)`, `resume(id)`, `kill(id)` | Lifecycle. `kill` deletes the files. |
| `exec(id, { cmd })` | Run a command and collect its output. |
| `readFile`, `readText`, `writeFile`, `deleteFile`, `listFiles` | Files, as text or bytes. |
| `ports(id)`, `previewUrl(sandbox, port)` | Open ports and their public URLs. |
| `createSession(id)` | Credentials for the sandbox's guest agent. |
| `limits()`, `usage({ from, to })` | Plan limits and cost. |

`templates.list()`, `templates.get(id)` and `templates.delete(id)` cover templates.

A command that runs past its own `timeoutSeconds` is stopped and returns `exitCode: 124`; it does not throw.

## Cloud VMs, CI and billing

```ts run
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea();

const account = await vmarea.billing.account();
console.log(account.currency, account.available.amountMinor); // minor units, as a string

for (const plan of await vmarea.vms.plans()) console.log(plan.code, plan.vcpu, plan.memoryMib);
for await (const vm of vmarea.vms.iter()) console.log(vm.name, vm.status);
console.log((await vmarea.billing.usage()).total);
```

Ordering and controlling a server:

```ts run
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea();
const [plan] = await vmarea.vms.plans();
const [image] = await vmarea.vms.images();
const { vm } = await vmarea.vms.create({ name: "web-1", planCode: plan.code, location: "fra", imageId: image.id, password: "a-long-unique-password-1" });
console.log(vm.name, vm.status);
const { action } = await vmarea.vms.stop(vm.id);
console.log("stop action", action.id);
```

`start`, `restart`, `resize` and `delete(id, name)` follow the same shape; `delete` needs the server's name as confirmation.

Money is a string in minor units (`amountMinor`) or a decimal string (`amount`). The SDK never converts it to a number.

## Errors

Every error extends `VMAreaError`. API errors extend `APIError` and carry `status`, `code`, `details`, `requestId` and `retryAfterSeconds`.

```ts run
import { APIError, NotFoundError, VMArea } from "@vmarea/sdk";

const vmarea = new VMArea();
try {
  await vmarea.sandboxes.get("does-not-exist");
} catch (err) {
  if (err instanceof NotFoundError) console.log("missing:", err.code, err.requestId);
  else if (err instanceof APIError && err.code === "insufficient_balance") console.log("add funds");
  else throw err;
}
```

| Class | When |
|---|---|
| `ValidationError` | 400, 413 and 422. `details.field` names the input. |
| `AuthenticationError` | 401. |
| `PaymentRequiredError` | 402, for example `insufficient_balance`. |
| `PermissionDeniedError` | 403, for example `insufficient_scope`. |
| `NotFoundError` | 404. |
| `ConflictError` | 409, for example `invalid_state`. |
| `RateLimitError` | 429. |
| `ServerError` | 5xx. |
| `APIConnectionError`, `APITimeoutError`, `AbortError` | No response: network failure, timeout, or your signal. |
| `ConfigurationError` | A bad option, before anything is sent. |

Error codes are an open set. Match the codes you handle and fall back to the class (the HTTP status) for the rest. The key and request headers never appear in an error.

## Retries and idempotency

The SDK retries only when repeating the call cannot do harm.

- `GET` calls are retried on network errors, 408, 500, 502, 503 and 504.
- A `429 rate_limited` is retried for every call, because the request was refused before it ran. Other 429s, such as `concurrency_limit_reached`, are not.
- A call that changes something is retried on a network error or a 5xx only when it carries an `Idempotency-Key`. `create`, `pause`, `resume`, `kill` and the VM calls get a generated key, reused on every attempt. `exec`, `writeFile` and `deleteFile` get none unless you pass `idempotencyKey`, because the command or write may already have happened.
- `409 idempotency_in_progress` is retried.
- It waits for `Retry-After`. If the server asks for longer than `maxDelayMs` (30 s), the error is thrown at once.

```ts
await vmarea.sandboxes.create({}, { idempotencyKey: "job-1234" }); // safe to repeat
```

The API remembers a key for 24 hours and stores client errors with it: repeating a key after a `402` returns the same `402`. Use a new key after you fix the cause.

```ts
const vmarea = new VMArea({ retry: { maxRetries: 4, baseDelayMs: 250, maxDelayMs: 10_000 } });
const noRetries = new VMArea({ retry: false });
```

## Timeouts and cancellation

Each attempt has a timeout: 60 seconds by default, the command's own timeout plus 15 seconds for `exec`, ten minutes for file transfers. Set `timeoutMs` on the client or on a call. An `AbortSignal` cancels the call, including the waits between retries, and closes the connection so the API stops the work.

```ts run
import { AbortError, VMArea } from "@vmarea/sdk";

const vmarea = new VMArea({ timeoutMs: 30_000 });
const controller = new AbortController();
const pending = vmarea.sandboxes.list({}, { signal: controller.signal });
controller.abort();
await pending.catch((err) => console.log(err instanceof AbortError ? "cancelled" : err));
```

After a timeout or cancellation you cannot know whether the server finished the call. Repeat a `create` with the same `idempotencyKey` to get the one sandbox it made.

## Secrets

`agentToken` and session tokens are readable (`sandbox.agentToken`) but not enumerable, so `console.log(sandbox)` and `JSON.stringify(sandbox)` leave them out. The API key lives in a private field. Keep API keys on your server: a key shipped to a browser is readable by every visitor.

## Works with the E2B SDK

Existing code written for the E2B SDK runs on VMArea by pointing it at the compatible endpoint: set `E2B_DOMAIN=vmarea.app` and `E2B_API_KEY` to your VMArea key. This package does not need it.

## Types

Request and response types come from `spec/vmarea-api.yaml`. Import `Schemas`, `components`, `operations` or `paths` for anything the helpers do not cover. `pnpm sync-spec --check` fails when the pinned spec or the generated types drift from the API repository.

## Development

```sh
pnpm install
pnpm typecheck && pnpm lint && pnpm test && pnpm build
integration/run.sh pnpm --filter @vmarea/sdk test:integration   # real API code, needs a control-plane checkout
```
