# Changelog

## 0.2.2

- New README. No code changes.

## 0.2.1

- Types match the current API description. It now covers passkeys, two-step sign-in, sign-in sessions, organization webhooks and activity, sandbox snapshots and terminals, the CI usage report and Windows licences. The client has no new methods for these.
- Internal work notes are removed from the API descriptions in the types.
- Package pages link to the SDK documentation.

## 0.2.0

Orders by personal accounts, for the new API version.

- `vms.create` and `vms.resize` take an optional `startNow: { wordingVersion }`. It means: the person ordering agrees that the service starts now and that they pay for the days used if they cancel within 14 days. The SDK never sends it by itself. Business accounts send nothing.
- `ConsentRequiredError` (422 `consent_required`), a `ValidationError`, with `reason` and `wordingVersion`. Nothing was charged or created.
- `billing.status()` returns `startNow: { applies, wordingVersion }` on the new API version. Types include `cancelUntil`, `fullRefund` and `IpAddress.subscriptionId`, and the other additions of the API description.
- `startNow` is only for the new API version. An API that does not know the field accepts the request and ignores it, so no consent is recorded there. Everything else works on both.

## 0.1.1

First version on npm. The same code as 0.1.0, which was published on PyPI only.

## 0.1.0

First release. Zero runtime dependencies; ESM and CommonJS; types generated from the API's OpenAPI file.

- Sandboxes, templates, Cloud VMs, CI, billing reads (balance, status, usage, spend caps) and the organization, checked method by method against the OpenAPI file and a running API.
- Typed errors, per-attempt timeouts and `AbortSignal` cancellation.
- Retries only when repeating is safe: reads, `429 rate_limited`, `503` and `409 idempotency_in_progress`, and network errors for calls that carry an `Idempotency-Key`. One key per call is reused on every attempt; `Retry-After` is honoured. A keyed write is not repeated after `500`, `502` or `504`, because the API replays those for the same key.
- Sandbox lists filter by metadata as one `key=value&...` string; `resume` sends no body unless you pass a timeout; usage amounts are money objects.
- Secrets are kept out of logs, errors and `JSON.stringify` output.
- `onTimeout` and `autoResume` can be changed on a running sandbox. An `Idempotency-Key` belongs to one method and path. API errors expose `reason`.
