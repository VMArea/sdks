// Unit tests for retries, typed errors, pagination and idempotency keys using a fake fetch.
import { describe, expect, it } from "vitest";
import { ConflictError, RateLimitError, VMArea, collect, newIdempotencyKey, paginate } from "../src/index.js";

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

describe("retry", () => {
  it("retries 429 then succeeds", async () => {
    let n = 0;
    const calls: Request[] = [];
    const c = new VMArea({
      apiKey: "vma_live_x",
      baseUrl: "http://t",
      retry: { baseDelayMs: 1 },
      fetch: (async (req: Request) => {
        calls.push(req);
        return ++n < 3 ? json(429, { error: { code: "rate_limited", message: "slow", requestId: "r" } }, { "retry-after": "0" }) : json(200, { data: [], nextCursor: null });
      }) as typeof fetch,
    });
    const page = await c.sandboxes.list();
    expect(page.data).toEqual([]);
    expect(n).toBe(3);
    expect(calls[0]?.headers.get("authorization")).toBe("Bearer vma_live_x");
  });

  it("gives up and throws RateLimitError", async () => {
    const c = new VMArea({
      apiKey: "k", baseUrl: "http://t", retry: { maxRetries: 1, baseDelayMs: 1 },
      fetch: (async () => json(429, { error: { code: "rate_limited", message: "m", requestId: "req_1", details: { retryAfterSeconds: 2 } } })) as unknown as typeof fetch,
    });
    const err = await c.sandboxes.list().catch((e) => e);
    expect(err).toBeInstanceOf(RateLimitError);
    expect(err.code).toBe("rate_limited");
    expect(err.requestId).toBe("req_1");
    expect(err.retryAfterSeconds).toBe(2);
  });
});

describe("errors", () => {
  it("maps 409 invalid_state to ConflictError with details", async () => {
    const c = new VMArea({
      apiKey: "k", baseUrl: "http://t", retry: false,
      fetch: (async () => json(409, { error: { code: "invalid_state", message: "paused", details: { state: "paused" }, requestId: "r" } })) as unknown as typeof fetch,
    });
    const err = await c.sandboxes.exec("s", { cmd: "ls" }).catch((e) => e);
    expect(err).toBeInstanceOf(ConflictError);
    expect(err.code).toBe("invalid_state");
    expect(err.details["state"]).toBe("paused");
  });
});

describe("idempotency", () => {
  it("sends a generated key on create and honours a supplied one", async () => {
    const seen: (string | null)[] = [];
    const c = new VMArea({
      apiKey: "k", baseUrl: "http://t", retry: false,
      fetch: (async (req: Request) => {
        seen.push(req.headers.get("idempotency-key"));
        return json(201, { id: "x" });
      }) as unknown as typeof fetch,
    });
    await c.sandboxes.create({});
    await c.sandboxes.create({}, { idempotencyKey: "mine" });
    expect(seen[0]).toMatch(/^[0-9a-f-]{36}$/);
    expect(seen[1]).toBe("mine");
    expect(newIdempotencyKey()).not.toBe(newIdempotencyKey());
  });
});

describe("pagination", () => {
  it("follows cursors", async () => {
    const pages = [{ data: [1, 2], nextCursor: "a" }, { data: [3], nextCursor: null }];
    const seen: (string | undefined)[] = [];
    let i = 0;
    const out = await collect(paginate(async (cur) => { seen.push(cur); return pages[i++]!; }));
    expect(out).toEqual([1, 2, 3]);
    expect(seen).toEqual([undefined, "a"]);
  });
});
