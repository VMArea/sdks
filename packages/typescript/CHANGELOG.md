# Changelog

## 0.1.0

First release. Zero runtime dependencies; ESM and CommonJS; types generated from the API's OpenAPI file.

- Sandboxes, templates, Cloud VMs, billing, CI and account resources, checked method by method against the OpenAPI file and the running API.
- Typed errors, retries that never repeat an unsafe call without an idempotency key, per-attempt timeouts and `AbortSignal` cancellation.
- Secrets are kept out of logs, errors and `JSON.stringify` output.
