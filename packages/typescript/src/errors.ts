// Typed errors for the VMArea API, mapped from the error catalogue in spec/ERRORS.md. No error ever carries request headers or the API key.

export interface ErrorBody {
  error?: { code?: unknown; message?: unknown; details?: unknown; requestId?: unknown };
}

/** Base class for every error this SDK throws. */
export class VMAreaError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = new.target.name;
  }
}

/** Invalid client configuration, such as a missing API key. Thrown before any request is sent. */
export class ConfigurationError extends VMAreaError {}

/** The request never produced an HTTP response (DNS, TLS, reset). Whether the server acted on it is unknown. */
export class APIConnectionError extends VMAreaError {}

/** The per-request timeout elapsed. Whether the server acted on it is unknown. */
export class APITimeoutError extends APIConnectionError {}

/** The caller's AbortSignal fired. Whether the server acted on it is unknown. */
export class AbortError extends VMAreaError {}

/** The API answered with an error status. `code` is the stable machine-readable code; unknown codes are kept as is. */
export class APIError extends VMAreaError {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string | undefined;
  readonly retryAfterSeconds: number | undefined;

  constructor(status: number, body: ErrorBody | undefined, headers?: Headers) {
    const e = body?.error;
    super(typeof e?.message === "string" && e.message ? e.message : `Request failed with status ${status}`);
    this.status = status;
    this.code = typeof e?.code === "string" && e.code ? e.code : "unknown_error";
    this.details = e?.details && typeof e.details === "object" && !Array.isArray(e.details) ? (e.details as Record<string, unknown>) : {};
    this.requestId = (typeof e?.requestId === "string" ? e.requestId : undefined) ?? headers?.get("x-request-id") ?? undefined;
    const fromHeader = parseRetryAfter(headers?.get("retry-after") ?? null);
    const fromDetails = this.details["retryAfterSeconds"];
    this.retryAfterSeconds = fromHeader ?? (typeof fromDetails === "number" ? fromDetails : undefined);
  }

  /** `details.reason`, when the API says why: for example which limit a 429 `rate_limited` hit. */
  get reason(): string | undefined {
    const r = this.details["reason"];
    return typeof r === "string" ? r : undefined;
  }

  toJSON(): Record<string, unknown> {
    return { name: this.name, status: this.status, code: this.code, message: this.message, details: this.details, requestId: this.requestId };
  }
}

export class ValidationError extends APIError {}
/**
 * 422 `consent_required`: nothing was charged or created. With `reason` `start_now`, ask the person to agree that the service starts now and that
 * they pay for the days used if they cancel within 14 days, then send `startNow: { wordingVersion }`. Other reasons name another consent.
 */
export class ConsentRequiredError extends ValidationError {
  /** The version to send as `startNow.wordingVersion`; set when `reason` is `start_now`. */
  get wordingVersion(): string | undefined {
    const v = this.details["wordingVersion"];
    return typeof v === "string" ? v : undefined;
  }
}
export class AuthenticationError extends APIError {}
export class PaymentRequiredError extends APIError {}
export class PermissionDeniedError extends APIError {}
export class NotFoundError extends APIError {}
export class ConflictError extends APIError {}
export class RateLimitError extends APIError {}
export class ServerError extends APIError {}

/** Seconds from a Retry-After header, which is either a number of seconds or an HTTP date. */
export function parseRetryAfter(value: string | null): number | undefined {
  if (!value) return undefined;
  const n = Number(value);
  if (Number.isFinite(n)) return n >= 0 ? n : undefined;
  const at = Date.parse(value);
  return Number.isNaN(at) ? undefined : Math.max(0, (at - Date.now()) / 1000);
}

/** Most specific error class for a response; unknown codes fall back to the HTTP status. */
export function errorFromResponse(status: number, body: ErrorBody | undefined, headers?: Headers): APIError {
  if (status === 429) return new RateLimitError(status, body, headers);
  if (status === 401) return new AuthenticationError(status, body, headers);
  if (status === 402) return new PaymentRequiredError(status, body, headers);
  if (status === 403) return new PermissionDeniedError(status, body, headers);
  if (status === 404) return new NotFoundError(status, body, headers);
  if (status === 409) return new ConflictError(status, body, headers);
  if (status === 422 && body?.error?.code === "consent_required") return new ConsentRequiredError(status, body, headers);
  if (status === 400 || status === 413 || status === 422) return new ValidationError(status, body, headers);
  if (status >= 500) return new ServerError(status, body, headers);
  return new APIError(status, body, headers);
}
