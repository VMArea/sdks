# @vmarea/sdk

TypeScript client for the VMArea API: sandboxes, Cloud VMs, CI and billing. No runtime dependencies. Types come from the API's OpenAPI file.

- Node 20 or later. It only needs `fetch`, so it should also run on Bun, Deno and edge runtimes, but only Node is tested.
- ESM and CommonJS, with type declarations for both.
- Typed errors, safe retries, per-request timeouts and cancellation.

```sh
npm install @vmarea/sdk
```

Create an API key in the dashboard and export it as `VMAREA_API_KEY`. Keys carry scopes such as `sandboxes:write`, `vms:read` and `billing:read`; a call without the scope fails with `insufficient_scope`. A key never has more rights than its creator has now: after a change of role it loses the scopes the new role does not allow (`insufficient_scope`), and it stops working when the person leaves the organization.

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
| `update(id, params)`, `setTimeout(id, seconds)` | Change lifetime, metadata, egress rules, `onTimeout` or `autoResume`. |
| `pause(id)`, `resume(id)`, `kill(id)` | Lifecycle. `pause` answers with status `pausing`, then `paused`. `resume` keeps the sandbox's lifetime unless you pass `timeoutSeconds`. `kill` deletes the files. |
| `exec(id, { cmd })` | Run a command and collect its output. |
| `readFile`, `readText`, `writeFile`, `deleteFile`, `listFiles` | Files, as text or bytes. |
| `ports(id)`, `previewUrl(sandbox, port)` | Open ports and their public URLs. |
| `createSession(id)` | Credentials for the sandbox's guest agent. |
| `limits()`, `usage({ from, to })` | Plan limits and cost. |

`templates.list()`, `templates.get(id)` and `templates.delete(id)` cover templates.

Filter a list by metadata with `list({ metadata: { team: "web" } })`; a sandbox must match every pair.

`update(id, { onTimeout: "pause", autoResume: true })` works while the sandbox is running. In any other state a change to either fails with `invalid_state` (409) and nothing in the request is applied.

A command that runs past its own `timeoutSeconds` is stopped and returns `exitCode: 124`; it does not throw.

## Cloud VMs, CI and billing

```ts run
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea();

const account = await vmarea.billing.account();
console.log(account.currency, account.available.amountMinor); // minor units, as a string
console.log((await vmarea.billing.spendCaps()).data); // [] until you set a cap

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
const { vm } = await vmarea.vms.create({ name: "web-1", planCode: plan.code, location: "de-germany", imageId: image.id, password: "a-long-unique-password-1" });

let server = vm;
while (server.status === "PROVISIONING") {
  await new Promise((resolve) => setTimeout(resolve, 2000));
  server = await vmarea.vms.get(vm.id);
}
console.log(server.name, server.status);

const { action } = await vmarea.vms.stop(vm.id);
console.log("stop action", action.id);
```

### Starting at once (personal accounts)

A personal account must agree before a paid service starts: the person ordering agrees that the service starts now and that they pay for the days used if they cancel within 14 days. Ask them, then pass `startNow`. The SDK never sends it by itself; business accounts send nothing. `vms.create` takes it for a new server, `vms.resize` for an upgrade while the subscription's `cancelUntil` is set.

```ts
const { startNow } = await vmarea.billing.status(); // { applies, wordingVersion }, on the new API version
await vmarea.vms.create({
  ...order,
  ...(startNow?.applies && personAgreed ? { startNow: { wordingVersion: startNow.wordingVersion } } : {}),
});
```

Without it the call throws `ConsentRequiredError`, with `reason` `start_now` and `wordingVersion`, and nothing is charged or created.

`start`, `restart`, `resize` and `delete(id, name)` follow the same shape; `delete` needs the server's name as confirmation and is final unless the server has the backup add-on.

Money is an object with a `currency` and a string: minor units (`amountMinor`) for posted amounts, or a decimal (`amount`) for rates and usage. The SDK never converts it to a number.

## Errors

Every error extends `VMAreaError`. API errors extend `APIError` and carry `status`, `code`, `details`, `requestId` and `retryAfterSeconds`. `reason` is `details.reason` when the API says why, for example which limit a `429 rate_limited` hit.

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
| `ConsentRequiredError` | 422 `consent_required`, a `ValidationError`. |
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

The SDK retries only when repeating the call cannot do harm. A call that creates or changes something carries one `Idempotency-Key`, and every attempt of that call reuses it.

- A `429 rate_limited` is retried for every call, because the request was refused before it ran. Other 429s, such as `concurrency_limit_reached`, are not.
- A `503` is a refusal that frees the key, so it is retried for reads and for calls that carry a key.
- A network error or timeout is retried for reads and for calls that carry a key. The API answers a repeated key with the first result.
- `GET` calls are also retried on 408, 500, 502 and 504. A call with a key is not: the API replays a `500`, `502` or `504` for the same key for 24 hours, so repeating it cannot help. Check whether the change happened, then use a new key.
- `409 idempotency_in_progress` is retried.
- `create`, `update`, `pause`, `resume`, `kill` and the VM calls get a generated key. `exec`, `writeFile` and `deleteFile` get none unless you pass `idempotencyKey`, because the command or write may already have happened.
- It waits for `Retry-After`. If the server asks for longer than `maxDelayMs` (30 s), the error is thrown at once.

```ts
await vmarea.sandboxes.create({}, { idempotencyKey: "job-1234" }); // safe to repeat
```

The API remembers a key for 24 hours for a success and for `500`, `502` and `504`. A refusal (any 4xx, or `503`) is not stored: after a `402`, fix the cause and send the same key again. A key belongs to one method and path: the same key with a different body, or on another call, fails with `idempotency_key_reused` (422). A key is 1 to 255 characters.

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

Request and response types come from the API's OpenAPI file. Import `Schemas`, `components`, `operations` or `paths` for anything the helpers do not cover.
