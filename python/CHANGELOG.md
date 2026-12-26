# Changelog

## 0.2.2

- New README. No code changes.

## 0.2.1

- Types match the current API description. It now covers passkeys, two-step sign-in, sign-in sessions, organization webhooks and activity, sandbox snapshots and terminals, the CI usage report and Windows licences. The client has no new methods for these.
- Internal work notes are removed from the API descriptions in the types.
- Package pages link to the SDK documentation.

## 0.2.0

Orders by personal accounts, for the new API version.

- `vms.create` and `vms.resize` take an optional `start_now={"wordingVersion": ...}`. It means: the person ordering agrees that the service starts now and that they pay for the days used if they cancel within 14 days. The SDK never sends it by itself. Business accounts send nothing.
- `ConsentRequiredError` (422 `consent_required`), a `ValidationError`, with `reason` and `wording_version`. Nothing was charged or created.
- `billing.status()` returns `startNow: {"applies", "wordingVersion"}` on the new API version. `vmarea.types` has `Subscription`, `SubscriptionCancellation`, `Payment` and `IpAddress` with `cancelUntil`, `fullRefund` and `subscriptionId`.
- `start_now` is only for the new API version. An API that does not know the field accepts the request and ignores it, so no consent is recorded there. Everything else works on both.

## 0.1.1

Version number only, to match the TypeScript SDK. The code is that of 0.1.0.

## 0.1.0

First release. Sync and async clients on `httpx`, types generated from the API's OpenAPI file, typed errors, per-phase timeouts, and secrets hidden from `repr` and logs.

- Sandboxes, templates, Cloud VMs, CI, billing reads (balance, status, usage, spend caps) and the organization.
- Retries only when repeating is safe: reads, `429 rate_limited`, `503` and `409 idempotency_in_progress`, and network errors for calls that carry an `Idempotency-Key`. One key per call is reused on every attempt; `Retry-After` is honoured. A keyed write is not repeated after `500`, `502` or `504`, because the API replays those for the same key.
- Sandbox lists filter by metadata as one `key=value&...` string; `resume` sends no body unless you pass a timeout; usage amounts are money objects.
- `on_timeout` and `auto_resume` can be changed on a running sandbox. An `Idempotency-Key` belongs to one method and path. API errors expose `reason`.
