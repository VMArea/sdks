<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/VMArea/sdks/main/.github/assets/banner-typescript-dark.png">
  <img src="https://raw.githubusercontent.com/VMArea/sdks/main/.github/assets/banner-typescript-light.png" alt="VMArea TypeScript SDK" width="100%">
</picture>

# @vmarea/sdk

[![CI](https://img.shields.io/github/actions/workflow/status/VMArea/sdks/ci.yml?branch=main&label=CI&style=flat-square&labelColor=0B0C0E)](https://github.com/VMArea/sdks/actions/workflows/ci.yml)
[![npm version](https://img.shields.io/npm/v/@vmarea/sdk?label=npm&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://www.npmjs.com/package/@vmarea/sdk)
[![npm downloads per month](https://img.shields.io/npm/dm/@vmarea/sdk?label=downloads&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://www.npmjs.com/package/@vmarea/sdk)
[![Supported Node versions](https://img.shields.io/node/v/@vmarea/sdk?label=node&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://www.npmjs.com/package/@vmarea/sdk)
[![License: Apache 2.0](https://img.shields.io/github/license/VMArea/sdks?style=flat-square&labelColor=0B0C0E&color=C6F432)](https://github.com/VMArea/sdks/blob/main/LICENSE)

TypeScript client for the [VMArea](https://vmarea.com) API: sandboxes, Cloud VMs, CI and billing. It has no runtime dependencies and ships ESM, CommonJS and type declarations.

[Docs](https://docs.vmarea.com/en/sdks/typescript/) · [Dashboard](https://app.vmarea.com) · [Status](https://status.vmarea.com) · [Support](https://vmarea.com/en/contact/) · [Changelog](https://github.com/VMArea/sdks/blob/main/packages/typescript/CHANGELOG.md)

## Install

```sh
npm install @vmarea/sdk
```

Node 20 or later. [Create an API key](https://app.vmarea.com/api-keys) and set it as `VMAREA_API_KEY`. A key has [scopes](https://docs.vmarea.com/en/platform/api-keys/); this example needs `sandboxes:write`.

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
| `create`, `get`, `list`, `iter` | Start a sandbox, read one, one page or all of them |
| `exec` | Run a command and collect its output |
| `readFile`, `readText`, `writeFile`, `deleteFile`, `listFiles` | Files, as text or bytes |
| `ports`, `previewUrl` | Open ports and their public URLs |
| `update`, `setTimeout` | Change lifetime, metadata, network rules, `onTimeout` or `autoResume` |
| `pause`, `resume`, `kill` | `kill` deletes the files |
| `limits`, `usage` | Limits of your plan, and cost |

A command that runs past its `timeoutSeconds` is stopped and returns `exitCode: 124`. It does not throw. `list({ metadata: { team: "web" } })` returns the sandboxes that match every pair.

## Cloud VMs, CI and billing

```ts run
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea();

for (const plan of await vmarea.vms.plans()) console.log(plan.code, plan.vcpu, plan.memoryMib);
for await (const vm of vmarea.vms.iter()) console.log(vm.name, vm.status);

const account = await vmarea.billing.account();
console.log(account.currency, account.available.amountMinor); // minor units, as a string
```

`vms.create` orders a server and charges the first month:

```ts run
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea();
const [plan] = await vmarea.vms.plans();
const [image] = await vmarea.vms.images();

const { vm } = await vmarea.vms.create({
  name: "web-1",
  planCode: plan.code,
  location: "de-germany", // or "united-states-ny"
  imageId: image.id,
  password: "a-long-unique-password-1",
});

let server = vm;
while (server.status === "PROVISIONING") {
  await new Promise((resolve) => setTimeout(resolve, 2000));
  server = await vmarea.vms.get(vm.id);
}
console.log(server.name, server.status);
```

`vms.start`, `stop`, `restart`, `resize` and `delete(id, name)` manage it. Deleting is final unless the server has the backup add-on.

<details>
<summary>Personal accounts: <code>startNow</code></summary>

On a personal account, the person ordering has to agree that the service starts now and that they pay for the days used if they cancel within 14 days. Ask them, then pass `startNow`. The SDK never sends it by itself, and business accounts leave it out.

```ts
const { startNow } = await vmarea.billing.status();
await vmarea.vms.create({
  ...order,
  ...(startNow?.applies && personAgreed ? { startNow: { wordingVersion: startNow.wordingVersion } } : {}),
});
```

Without it the call throws `ConsentRequiredError`, and nothing is charged or created. `vms.resize` takes it too, for an upgrade while the subscription's `cancelUntil` is set.

</details>

## Errors

Every error extends `VMAreaError`. API errors extend `APIError` and carry `status`, `code`, `details` and `requestId`.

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

<details>
<summary>All error classes</summary>

| Class | When |
|---|---|
| `ValidationError` | 400, 413 and 422. `details.field` names the input |
| `ConsentRequiredError` | 422 `consent_required`, a `ValidationError` |
| `AuthenticationError` | 401 |
| `PaymentRequiredError` | 402, for example `insufficient_balance` |
| `PermissionDeniedError` | 403, for example `insufficient_scope` |
| `NotFoundError` | 404 |
| `ConflictError` | 409, for example `invalid_state` |
| `RateLimitError` | 429 |
| `ServerError` | 5xx |
| `APIConnectionError`, `APITimeoutError`, `AbortError` | No response: network failure, timeout, or your signal |
| `ConfigurationError` | A bad option, before anything is sent |

New error codes can appear. Handle the codes you know and use the class for the rest.

</details>

## Retries and timeouts

The SDK repeats a call only when that cannot do harm: reads, refused calls (`429 rate_limited`, `503`), and network errors on calls that carry an `Idempotency-Key`. Calls that create or change something get a key by themselves. `exec`, `writeFile` and `deleteFile` do not, because the work may already have happened; pass `idempotencyKey` if repeating is fine.

```ts
const vmarea = new VMArea({ timeoutMs: 30_000, retry: { maxRetries: 4 } });
await vmarea.sandboxes.create({}, { idempotencyKey: "job-1234" }); // safe to repeat
```

Each attempt has 60 seconds by default, `exec` the command's own timeout plus 15 seconds, and file transfers ten minutes. Every call also takes an `AbortSignal` as `signal`.

<details>
<summary>Exact rules</summary>

- `GET` calls are also retried on 408, 500, 502 and 504. A call with a key is not, because the API gives the same answer to that key for 24 hours. Check whether the change happened, then use a new key.
- `409 idempotency_in_progress` is retried. Other 429s, such as `concurrency_limit_reached`, are not.
- The SDK waits for `Retry-After`. If that is longer than `maxDelayMs` (30 seconds), it throws at once.
- After a 4xx or a `503` you can send the same key again once the cause is fixed.
- A key belongs to one method, path and body. Using it for something else fails with `idempotency_key_reused` (422).

</details>

## Secrets

Keep API keys on your server: a key shipped to a browser is readable by every visitor. `sandbox.agentToken` and session tokens are left out of `console.log(sandbox)` and `JSON.stringify(sandbox)`, and the key never appears in an error.

## Support

Report bugs and ask questions in the [issues](https://github.com/VMArea/sdks/issues). For anything about your account, write to [hello@vmarea.com](mailto:hello@vmarea.com). Report security problems to [security@vmarea.com](mailto:security@vmarea.com), not in an issue.

The SDK is in beta until version 1.0.

## License

[Apache 2.0](https://github.com/VMArea/sdks/blob/main/LICENSE). Copyright 2026 RENEWBYTE LABS LTD.
