// Typed errors for the VMArea API, mapped from the error catalogue in spec/ERRORS.md.

export interface ErrorBody {
  error?: { code?: string; message?: string; details?: Record<string, unknown>; requestId?: string };
}

export class VMAreaError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | undefined;
  readonly retryAfterSeconds: number | undefined;

  constructor(status: number, body: ErrorBody | undefined, headers?: Headers) {
    const e = body?.error;
    super(e?.message ?? `Request failed with status ${status}`);
    this.name = new.target.name;
    this.status = status;
    this.code = e?.code ?? "unknown_error";
    this.details = e?.details ?? {};
    this.requestId = e?.requestId ?? headers?.get("x-request-id") ?? undefined;
    const ra = headers?.get("retry-after");
    const detail = this.details["retryAfterSeconds"];
    this.retryAfterSeconds = ra && !Number.isNaN(Number(ra)) ? Number(ra) : typeof detail === "number" ? detail : undefined;
  }
}

export class ValidationError extends VMAreaError {}
export class AuthenticationError extends VMAreaError {}
export class PaymentRequiredError extends VMAreaError {}
export class PermissionError extends VMAreaError {}
export class NotFoundError extends VMAreaError {}
export class ConflictError extends VMAreaError {}
export class RateLimitError extends VMAreaError {}
export class ServerError extends VMAreaError {}

/** Codes that always mean "retry later", whatever the status. */
export const RETRYABLE_CODES = new Set([
  "rate_limited", "idempotency_in_progress", "vm_busy", "capacity_unavailable",
  "region_unavailable", "maintenance", "start_timeout", "internal_error",
]);

/** Build the most specific error class for a response; unknown codes fall back to the HTTP status. */
export function errorFromResponse(status: number, body: ErrorBody | undefined, headers?: Headers): VMAreaError {
  if (status === 429) return new RateLimitError(status, body, headers);
  if (status === 401) return new AuthenticationError(status, body, headers);
  if (status === 402) return new PaymentRequiredError(status, body, headers);
  if (status === 403) return new PermissionError(status, body, headers);
  if (status === 404) return new NotFoundError(status, body, headers);
  if (status === 409) return new ConflictError(status, body, headers);
  if (status === 400 || status === 413 || status === 422) return new ValidationError(status, body, headers);
  if (status >= 500) return new ServerError(status, body, headers);
  return new VMAreaError(status, body, headers);
}
