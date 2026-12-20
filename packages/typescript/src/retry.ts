// Fetch wrapper that retries 429 and 503 with exponential backoff, honouring Retry-After.

export interface RetryOptions {
  /** Retries after the first attempt. Default 3. */
  maxRetries?: number;
  /** First backoff delay in ms. Default 500. */
  baseDelayMs?: number;
  /** Upper bound for any single wait in ms. Default 30000. */
  maxDelayMs?: number;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function withRetry(inner: typeof fetch, opts: RetryOptions = {}): typeof fetch {
  const max = opts.maxRetries ?? 3;
  const base = opts.baseDelayMs ?? 500;
  const cap = opts.maxDelayMs ?? 30_000;
  return async (input, init) => {
    const req = input instanceof Request ? input : new Request(input, init);
    for (let attempt = 0; ; attempt++) {
      const res = await inner(attempt < max ? req.clone() : req);
      if ((res.status !== 429 && res.status !== 503) || attempt >= max) return res;
      const ra = Number(res.headers.get("retry-after"));
      const backoff = Number.isFinite(ra) && ra > 0 ? ra * 1000 : base * 2 ** attempt * (0.5 + Math.random() / 2);
      await res.body?.cancel();
      await sleep(Math.min(backoff, cap));
    }
  };
}
