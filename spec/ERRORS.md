# VMArea API error codes

## Envelope

Native API (`api.vmarea.com/v1`):

```json
{"error": {"code": "insufficient_balance", "message": "Your balance is too low to start this. Add funds and try again.", "details": {"availableMinor": "-42", "currency": "USD"}, "requestId": "req_01HZX4K7T9QW3M2B8V6N5C1D0E"}}
```

SDK-compatible API (`api.vmarea.app`): `{"code": <http status>, "message": "...", "error_code": "<code>"}`.

Rules:
- `code` is stable and machine-readable. `message` is for people and can change; never parse it.
- `details` is optional structured context: `field` (validation), `retryAfterSeconds`, `blockers`, `payment`, `requiredScope`, `limit`.
- Every response has `X-Request-Id`; the error body repeats it as `requestId`.
- Codes and messages never name suppliers or internal software (no hypervisor, sandbox engine, backup, payment or hosting provider names, no node or host names). Internal detail is logged against `requestId` only. Payment-method names (card, PayPal, Pix, UPI, crypto) are allowed.
- 429 and 503 always send `Retry-After`.

## Catalogue

| HTTP | Code | When | Retry? |
|---|---|---|---|
| 400 | `invalid_request` | Schema or parameter validation failed. `details.field`, `details.reason`. | No |
| 400 | `invalid_code` | Sign-in or step-up code is wrong. | After fixing |
| 400 | `code_expired` | Sign-in or step-up code expired. | Request a new code |
| 400 | `passkey_refused` | The passkey was not accepted: unknown, removed, too late, or not verified. The answer never says which. | Try again |
| 401 | `unauthenticated` | Missing or invalid API key or session. | No |
| 401 | `session_expired` | Dashboard session expired. | Sign in again |
| 402 | `payment_required` | A purchase needs the customer to act (3DS, new card). `details.payment` holds the Payment. Nothing was created. | After paying |
| 402 | `insufficient_balance` | Balance check refused a start (`canStart` reason `INSUFFICIENT_BALANCE`). When an offer is accepted, `details` has `missingMinor`, `balanceMinor`, `priceMinor` and `currency`. | After top-up |
| 402 | `spend_cap_reached` | A spend cap with action PAUSE is reached (`SPEND_CAP_REACHED`). `details.capId`. | After raising the cap |
| 402 | `card_verification_required` | Sandboxes (create, resume), CI or a trial need a verified card or a settled payment. | After adding a card or paying |
| 402 | `billing_setup_required` | No billing profile or ledger currency (`BILLING_SETUP_REQUIRED`). | After setup |
| 402 | `payment_method_required` | The action needs a saved card (auto-recharge, invoice pay). | After adding a card |
| 422 | `payment_method_not_usable` | The card cannot be charged automatically (e.g. no active mandate). | With another card |
| 402 | `payment_failed` | The card was declined. `details.declineCode` is a generic category only. | With another method |
| 403 | `forbidden` | The session's role does not allow this. | No |
| 403 | `insufficient_scope` | The API key lacks a scope. `details.requiredScope`. | No |
| 403 | `session_required` | Endpoint is dashboard-only; API keys are refused. | No |
| 403 | `step_up_required` | Sensitive action needs a confirmation from the last 15 minutes (email code, passkey or authenticator code; authenticator for staff). | After step-up |
| 403 | `email_not_verified` | The user's email is not verified. When a Google or GitHub sign-in needs the address confirmed, `details.reason` is `code_sent`, with `verificationId` and `email` for `POST /auth/oauth/verify-email`. | After verifying |
| 403 | `second_step_required` | The first step of a sign-in is right and two-step sign-in is on. Finish with `POST /auth/second-step/verify` in the same browser, within 10 minutes. | After the second step |
| 403 | `signup_closed` | No account exists for this address and new sign-ups are refused. `details.reason`: `invite_only`, `paused`, `daily_limit`, `team_limit` (invitations by organizations are used up for today), `has_account` (another spelling of this mailbox has an account) or `unverified`. `details.waitlist`: `available` (with `waitlistTicket` for `POST /auth/waitlist`), `joined` or `unavailable`. Also when a person with an account may not create an organization now: `invite_only` or `paused`. | After an invitation |
| 403 | `account_suspended` | Account under abuse review or banned. | Contact support |
| 403 | `account_frozen` | Billing freeze (dispute, fraud warning, admin) (`ACCOUNT_FROZEN`). | Contact support |
| 403 | `account_closed` | Account is closing or closed (`ACCOUNT_CLOSED`). | No |
| 403 | `identity_check_required` | New paid resources wait for the identity check (`GET /identity-check`). Existing ones keep running. `details.requestPath` is the dashboard page. | After the check |
| 403 | `trust_limit_reached` | New-account limits on top-up size, burn rate or concurrency (`TRUST_LIMIT`). | Later, or ask support |
| 403 | `plan_required` | Feature needs Builder or Scale (custom templates, 16 vCPU sandboxes). | After upgrade |
| 403 | `beta_terms_required` | No longer returned. | No |
| 403 | `org_not_allowed` | This deployment starts compute only for selected organizations. Returned by sandbox create, resume and connect, template builds, server create, start, rebuild, resize and restore, CI connect and slot increases. | No |
| 403 | `ci_on_hold` | CI is on hold for this organization. | Contact support |
| 404 | `not_found` | Resource does not exist or belongs to another organization. `details.resource`. | No |
| 404 | `sandbox_not_found` | Sandbox id unknown to this organization. | No |
| 404 | `template_not_found` | Template name, alias or id unknown. | No |
| 404 | `not_available` | Feature or upstream route not offered (fork, volumes, secrets, events...). The SDK-compatible API answers 501 for a named SDK feature, because the SDKs read a 404 as a missing sandbox. | No |
| 409 | `conflict` | Generic state conflict. | Depends |
| 409 | `invalid_state` | Action not allowed in the current state (exec on a paused sandbox, start on a running server). `details.state`. | After state changes |
| 409 | `idempotency_in_progress` | First request with this Idempotency-Key is still running. | Yes, `Retry-After: 1` |
| 409 | `idempotency_request_mismatch` | Compat API only: same key, different body (upstream SDK semantics). | No |
| 409 | `already_exists` | Duplicate name or SSH key fingerprint, pending invitation for the email. | No |
| 409 | `resource_in_use` | Firewall, network, card or ISO is still attached or needed. | After detaching |
| 409 | `template_in_use` | Template has sandboxes. | After killing them |
| 409 | `vm_busy` | Another action is running on the server. `details.actionId`. | Yes |
| 409 | `protected` | Server has delete protection. | After turning it off |
| 409 | `service_suspended` | Server is suspended (unpaid or admin). | After paying |
| 409 | `location_full` | Plan or extra IP sold out at this location. | Other location, or later |
| 409 | `currency_locked` | Ledger currency is fixed after the first credit. When an offer is accepted, `details` has `currency` and `offerCurrency`. | No |
| 409 | `payment_pending` | A payment is still pending (blocks currency change). | After it ends or is cancelled |
| 409 | `closure_blocked` | Account closure blocked. `details.blockers[]`. | After resolving |
| 409 | `trial_not_eligible` | Trial cannot be claimed. No reason is given. | No |
| 409 | `github_not_connected` | CI call needs a GitHub connection. | After connecting |
| 409 | `github_already_connected` | Beta allows one GitHub organization per VMArea organization. | No |
| 409 | `installation_suspended` | The GitHub App is suspended on GitHub. | After unsuspending |
| 409 | `last_owner` | Change would leave the organization without an owner. | No |
| 409 | `backup_addon_required` | Backups need the daily backup add-on. | After enabling |
| 409 | `restore_window_expired` | Deleted server is past its 14-day restore window. | No |
| 413 | `payload_too_large` | Body or file over the limit (100 MiB files). | No |
| 422 | `idempotency_key_reused` | Native API: same Idempotency-Key with a different body, path or query. | No |
| 422 | `size_not_allowed` | vCPU/RAM/disk outside plan, ratio rules (512 MiB to 8 GiB per vCPU, 128 MiB steps, 1 or an even number of vCPU) or what the template can run. `details.reason` (`template` when the template is the limit), `details.field`. | No |
| 422 | `timeout_exceeds_plan` | Sandbox timeout above the plan's maximum run time. | No |
| 422 | `amount_out_of_range` | Top-up or auto-recharge amount outside min/max for currency, method and trust tier. `details.min`, `details.max`. | No |
| 422 | `unsupported_currency` | Currency is not USD, EUR or GBP. | No |
| 422 | `plan_unavailable` | Plan code unknown or retired. | No |
| 422 | `image_unavailable` | Image unknown, retired or not built for the location. | No |
| 422 | `downgrade_not_supported` | Server resize must go to a larger plan. | No |
| 422 | `confirmation_required` | Missing confirmation field (`confirmHostname`, `confirmRestart`, `acceptWindowsByol`, `confirmName`). | After confirming |
| 422 | `consent_required` | Top-up without `immediateSupplyConsent: true` (consent to immediate supply and acknowledgement that the 14-day cancellation right ends). With `details.reason: legal_documents`, the documents in `details.kinds` must be accepted before an offer. With `details.reason: start_now`, a personal account ordered a paid service, or an upgrade within its first 14 days, without `startNow`: nothing was charged or created; send `startNow` with `details.wordingVersion`. | After consenting |
| 422 | `github_personal_account` | CI beta supports GitHub organizations only. | No |
| 429 | `rate_limited` | Request rate limit. | Yes, `Retry-After` |
| 429 | `concurrency_limit_reached` | Too many running sandboxes or CI runners for the plan. `details.limit`. | After others stop |
| 429 | `vcpu_limit_reached` | Total running vCPU cap for the plan. | After others stop |
| 429 | `quota_exceeded` | Count quota: Cloud VMs, vCPU, memory and extra IPs (`details.limitKey`, `limit`, `used`, `requested`, `requestPath`), manual backup slots, snapshots, ISOs, private networks, firewalls, SSH keys, startup scripts, CI slots above review limit. | After freeing, or request a higher limit |
| 500 | `internal_error` | Unexpected error. Logged with full detail against `requestId`. | Yes, with backoff |
| 503 | `capacity_unavailable` | No capacity free in the region for this size, or too many requests are being handled right now. Nothing was started or charged. | Yes, `Retry-After` |
| 503 | `region_unavailable` | Region disabled or degraded. For Cloud VMs with `details.reason` `location_down`: the location is unavailable; nothing was changed or charged. | Yes, `Retry-After` |
| 503 | `product_closed` | New starts of this product are switched off for now. `details.product` (`sandboxes`, `ci`, `vms`). Running work continues. | Later |
| 503 | `maintenance` | Planned maintenance. | Yes |
| 504 | `start_timeout` | Sandbox create or resume did not finish in 30 s; it was killed and not billed. | Yes |
| 409 | `sandbox_snapshot_guest_agent_unresponsive` | Compat API only: protocol name kept because the SDKs act on it. | As the SDK says |

## Mappings

`billing.canStart` reasons: `ACCOUNT_CLOSED` → `account_closed`, `ACCOUNT_FROZEN` → `account_frozen`, `BILLING_SETUP_REQUIRED` → `billing_setup_required`, `INSUFFICIENT_BALANCE` → `insufficient_balance`, `SPEND_CAP_REACHED` → `spend_cap_reached`, `TRUST_LIMIT` → `trust_limit_reached`.

Upper-case codes are written in lower case here: `VM_BUSY` → `vm_busy`, `PLAN_UNAVAILABLE` → `plan_unavailable`, `LOCATION_FULL` → `location_full`, `PAYMENT_REQUIRED` → `payment_required`, `SERVICE_SUSPENDED` → `service_suspended`, `PROTECTED` → `protected`.
