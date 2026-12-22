// HTTP core: authentication, base URL checks, timeouts, cancellation, retries that are safe for the call, and error mapping. Zero dependencies, fetch only.
import {
  AbortError,
  ConfigurationError,
  APIConnectionError,
  type ErrorBody,
  APITimeoutError,
  VMAreaError,
  errorFromResponse,
  parseRetryAfter,
  type APIError,
} from "./errors.js";
import { newIdempotencyKey } from "./idempotency.js";
import { VERSION } from "./version.js";

export const DEFAULT_BASE_URL = "https://api.vmarea.com/v1";
const DEFAULT_TIMEOUT_MS = 60_000;

export interface RetryOptions {
  /** Retries after the first attempt. Default 2. */
  maxRetries?: number;
  /** First backoff delay in ms. Default 500. */
  baseDelayMs?: number;
  /** Longest wait between attempts in ms. A longer Retry-After stops retrying and throws. Default 30000. */
  maxDelayMs?: number;
}

export interface ClientOptions {
  /** API key (`vma_live_...`). Falls back to the VMAREA_API_KEY environment variable. */
  apiKey?: string;
  /** Defaults to https://api.vmarea.com/v1, or VMAREA_API_URL. Plain http is accepted for localhost only. */
  baseUrl?: string;
  /** Timeout in ms for each attempt, for every call. Default 60000, except exec (the command's timeout plus 15 s) and file transfers (10 min). */
  timeoutMs?: number;
  /** Retry policy. Pass `false` to disable retries. */
  retry?: RetryOptions | false;
  /** Custom fetch, for tests or proxies. */
  fetch?: typeof fetch;
  /** Extra headers on every request. Authorization cannot be overridden. */
  headers?: Record<string, string>;
}

export interface RequestOptions {
  /** Aborts the call, including waits between retries. */
  signal?: AbortSignal;
  /** Overrides the per-attempt timeout in ms. */
  timeoutMs?: number;
}

export interface MutatingOptions extends RequestOptions {
  /** Sent as Idempotency-Key. Calls that create billed resources get a generated key when you pass none. */
  idempotencyKey?: string;
}

export type Query = Record<string, string | number | boolean | undefined | null | Record<string, string>>;

export interface Call {
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  query?: Query;
  json?: unknown;
  body?: Uint8Array | string | Blob;
  contentType?: string;
  /** "auto": the SDK adds one key per logical call when none is given, and every attempt reuses it. "manual": only a key you pass. "none": never. */
  idempotency?: "auto" | "manual" | "none";
  response: "json" | "bytes" | "none";
  /** Default per-attempt timeout for this call, when the caller sets none. */
  defaultTimeoutMs?: number;
  options?: MutatingOptions;
}

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]", "::1"]);
const isBrowser = typeof window !== "undefined" && typeof (globalThis as { document?: unknown }).document !== "undefined";

function readEnv(name: string): string | undefined {
  const proc = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process;
  return proc?.env?.[name];
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new AbortError("The request was aborted."));
    const t = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(t);
      reject(new AbortError("The request was aborted."));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function buildQuery(query: Query | undefined): string {
  if (!query) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null) continue;
    if (typeof v === "object") {
      const pairs = Object.entries(v).map(([mk, mv]) => `${encodeURIComponent(mk)}=${encodeURIComponent(mv)}`);
      if (pairs.length) p.append(k, pairs.join("&"));
    } else p.append(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

/**
 * The API's own retry rules. 429 and an in-progress key are always worth another try. A 503 is a refusal that frees the key, so it is retried
 * when the call is a read or carries a key. Other 5xx on a call with a key are replayed by the server for 24 h, so repeating them cannot help;
 * on a read they are retried.
 */
function retryable(status: number, code: string | undefined, read: boolean, keyed: boolean): boolean {
  if (status === 429) return code === undefined || code === "rate_limited";
  if (status === 409) return code === "idempotency_in_progress";
  if (status === 503) return read || keyed;
  return read && (status === 408 || status === 500 || status === 502 || status === 504);
}

export class HttpCore {
  // Private fields are invisible to console.log, JSON.stringify and Object.entries, so the key cannot leak through the client object.
  readonly #apiKey: string;
  readonly #fetch: typeof fetch;
  readonly #timeoutMs: number | undefined;
  readonly #retry: Required<RetryOptions>;
  readonly #headers: Record<string, string>;
  readonly baseUrl: string;

  constructor(options: ClientOptions) {
    const key = options.apiKey ?? readEnv("VMAREA_API_KEY");
    if (!key || typeof key !== "string") throw new ConfigurationError("VMArea API key missing: pass apiKey or set VMAREA_API_KEY.");
    if ([...key].some((ch) => ch <= " " || ch === "\u007f")) throw new ConfigurationError("The VMArea API key contains whitespace or control characters.");
    this.#apiKey = key;
    const base = (options.baseUrl ?? readEnv("VMAREA_API_URL") ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
    let url: URL;
    try {
      url = new URL(base);
    } catch {
      throw new ConfigurationError("baseUrl is not a valid URL.");
    }
    if (url.protocol !== "https:" && !(url.protocol === "http:" && LOCAL_HOSTS.has(url.hostname))) {
      throw new ConfigurationError("baseUrl must use https (http is allowed for localhost only), so the API key is never sent in clear text.");
    }
    if (url.username || url.password) throw new ConfigurationError("baseUrl must not contain credentials.");
    this.baseUrl = base;
    this.#fetch = options.fetch ?? globalThis.fetch.bind(globalThis);
    this.#timeoutMs = options.timeoutMs;
    const r: RetryOptions = options.retry === false ? { maxRetries: 0 } : (options.retry ?? {});
    this.#retry = { maxRetries: r.maxRetries ?? 2, baseDelayMs: r.baseDelayMs ?? 500, maxDelayMs: r.maxDelayMs ?? 30_000 };
    this.#headers = { ...(options.headers ?? {}) };
    for (const k of Object.keys(this.#headers)) if (k.toLowerCase() === "authorization") delete this.#headers[k];
  }

  /** Sends one logical call and returns the parsed body. Throws a VMAreaError subclass on failure. */
  async send<T>(call: Call): Promise<T> {
    const opts = call.options ?? {};
    const mutating = call.method !== "GET";
    let key = opts.idempotencyKey;
    if (key !== undefined && (key.length === 0 || key.length > 255)) throw new ConfigurationError("idempotencyKey must be 1 to 255 characters.");
    if (mutating && key === undefined && call.idempotency === "auto") key = newIdempotencyKey();
    if (!mutating || call.idempotency === "none") key = undefined;
    const read = !mutating;
    const safe = read || key !== undefined;

    const headers: Record<string, string> = { Accept: call.response === "bytes" ? "application/octet-stream, application/json" : "application/json", ...this.#headers };
    if (!isBrowser) headers["User-Agent"] = `vmarea-sdk-typescript/${VERSION}`;
    headers["Authorization"] = `Bearer ${this.#apiKey}`;
    let body: BodyInit | undefined;
    if (call.json !== undefined) {
      body = JSON.stringify(call.json);
      headers["Content-Type"] = "application/json";
    } else if (call.body !== undefined) {
      body = call.body as BodyInit;
      headers["Content-Type"] = call.contentType ?? "application/octet-stream";
    }
    if (key) headers["Idempotency-Key"] = key;
    const url = `${this.baseUrl}${call.path}${buildQuery(call.query)}`;
    const timeoutMs = opts.timeoutMs ?? this.#timeoutMs ?? call.defaultTimeoutMs ?? DEFAULT_TIMEOUT_MS;

    for (let attempt = 0; ; attempt++) {
      const init: RequestInit = { method: call.method, headers, ...(body !== undefined ? { body } : {}) };
      let outcome: { value: unknown } | { error: APIError };
      try {
        outcome = await this.run(url, init, timeoutMs, opts.signal, async (res) => (res.ok ? { value: await this.parse(res, call.response) } : { error: await this.toError(res) }));
      } catch (err) {
        if (err instanceof AbortError || !safe || attempt >= this.#retry.maxRetries) throw err;
        await sleep(this.backoff(attempt, undefined) ?? 0, opts.signal);
        continue;
      }
      if ("value" in outcome) return outcome.value as T;
      const error = outcome.error;
      if (!retryable(error.status, error.code === "unknown_error" ? undefined : error.code, read, key !== undefined) || attempt >= this.#retry.maxRetries) throw error;
      const wait = this.backoff(attempt, error.retryAfterSeconds);
      if (wait === null) throw error;
      await sleep(wait, opts.signal);
    }
  }

  /** Delay before the next attempt in ms, or null when the server asked for a wait longer than we allow. */
  private backoff(attempt: number, retryAfterSeconds: number | undefined): number | null {
    if (retryAfterSeconds !== undefined) {
      const ms = retryAfterSeconds * 1000;
      return ms > this.#retry.maxDelayMs ? null : ms;
    }
    return Math.random() * Math.min(this.#retry.maxDelayMs, this.#retry.baseDelayMs * 2 ** attempt);
  }

  /** One attempt: the timeout and the caller's signal cover the response body as well as the headers. */
  private async run<R>(url: string, init: RequestInit, timeoutMs: number, signal: AbortSignal | undefined, handle: (res: Response) => Promise<R>): Promise<R> {
    if (signal?.aborted) throw new AbortError("The request was aborted.");
    const ctl = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      ctl.abort();
    }, timeoutMs);
    const onAbort = () => ctl.abort();
    signal?.addEventListener("abort", onAbort, { once: true });
    try {
      return await handle(await this.#fetch(url, { ...init, signal: ctl.signal }));
    } catch (err) {
      if (err instanceof VMAreaError) throw err;
      if (timedOut) throw new APITimeoutError(`The request timed out after ${timeoutMs} ms.`, { cause: err });
      if (signal?.aborted) throw new AbortError("The request was aborted.", { cause: err });
      throw new APIConnectionError("The request could not be completed: network error.", { cause: err });
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    }
  }

  private async parse(res: Response, mode: Call["response"]): Promise<unknown> {
    if (mode === "none" || res.status === 204) {
      await res.body?.cancel().catch(() => undefined);
      return undefined;
    }
    if (mode === "bytes") return new Uint8Array(await res.arrayBuffer());
    const text = await res.text();
    if (!text) return undefined;
    try {
      return JSON.parse(text) as unknown;
    } catch {
      throw new VMAreaError("The API returned a response that is not valid JSON.");
    }
  }

  private async toError(res: Response): Promise<APIError> {
    let body: ErrorBody | undefined;
    try {
      const parsed: unknown = JSON.parse(await res.text());
      if (parsed && typeof parsed === "object") body = parsed as ErrorBody;
    } catch {
      body = undefined;
    }
    return errorFromResponse(res.status, body, res.headers);
  }
}

export { parseRetryAfter };
