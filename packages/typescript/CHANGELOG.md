# Changelog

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
