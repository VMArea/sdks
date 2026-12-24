# Changelog

## 0.1.1

Version number only, to match the TypeScript SDK. The code is that of 0.1.0.

## 0.1.0

First release. Sync and async clients on `httpx`, types generated from the API's OpenAPI file, typed errors, per-phase timeouts, and secrets hidden from `repr` and logs.

- Sandboxes, templates, Cloud VMs, CI, billing reads (balance, status, usage, spend caps) and the organization.
- Retries only when repeating is safe: reads, `429 rate_limited`, `503` and `409 idempotency_in_progress`, and network errors for calls that carry an `Idempotency-Key`. One key per call is reused on every attempt; `Retry-After` is honoured. A keyed write is not repeated after `500`, `502` or `504`, because the API replays those for the same key.
- Sandbox lists filter by metadata as one `key=value&...` string; `resume` sends no body unless you pass a timeout; usage amounts are money objects.
- `on_timeout` and `auto_resume` can be changed on a running sandbox. An `Idempotency-Key` belongs to one method and path. API errors expose `reason`.
