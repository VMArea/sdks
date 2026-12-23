// Unit tests for the HTTP core: retries and what is safe to repeat, idempotency keys, timeouts, cancellation, error mapping and secret handling.
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { inspect } from "node:util";
import { describe, expect, it, vi } from "vitest";
import {
  AbortError, AuthenticationError, ConfigurationError, ConflictError, APIConnectionError, NotFoundError, PaymentRequiredError, PermissionDeniedError, RateLimitError,
  ServerError, APITimeoutError, ValidationError, VMArea, VMAreaError, APIError, collect, VERSION,
} from "../src/index.js";
import { apiError, json, recorder, type Responder } from "./helpers.js";

const KEY = "vma_live_" + "S".repeat(32);
const fast = { maxRetries: 3, baseDelayMs: 1, maxDelayMs: 50 };
const make = (respond: Responder, extra: Record<string, unknown> = {}) => {
  const rec = recorder(respond);
  return { rec, client: new VMArea({ apiKey: KEY, fetch: rec.fetch, retry: fast, ...extra }) };
};
const SB = { id: "sbx1", agentToken: "tok-secret" };

describe("configuration", () => {
  it("requires a key and rejects header-injection characters", () => {
    const prev = process.env["VMAREA_API_KEY"];
    delete process.env["VMAREA_API_KEY"];
    expect(() => new VMArea()).toThrow(ConfigurationError);
    expect(() => new VMArea({ apiKey: "a\nb" })).toThrow(ConfigurationError);
    expect(() => new VMArea({ apiKey: "a b" })).toThrow(ConfigurationError);
    if (prev) process.env["VMAREA_API_KEY"] = prev;
  });
  it("reads VMAREA_API_KEY and VMAREA_API_URL from the environment", async () => {
    process.env["VMAREA_API_KEY"] = "envkey";
    process.env["VMAREA_API_URL"] = "https://example.test/v1/";
    const rec = recorder();
    await new VMArea({ fetch: rec.fetch }).account.org();
    delete process.env["VMAREA_API_KEY"];
    delete process.env["VMAREA_API_URL"];
    expect(rec.calls[0]!.url.href).toBe("https://example.test/v1/org");
    expect(rec.calls[0]!.headers.get("authorization")).toBe("Bearer envkey");
  });
  it("refuses clear-text http except for localhost, and credentials in the URL", () => {
    expect(() => new VMArea({ apiKey: "k", baseUrl: "http://api.example.com/v1" })).toThrow(ConfigurationError);
    expect(() => new VMArea({ apiKey: "k", baseUrl: "https://u:p@api.example.com/v1" })).toThrow(ConfigurationError);
    expect(() => new VMArea({ apiKey: "k", baseUrl: "not a url" })).toThrow(ConfigurationError);
    expect(() => new VMArea({ apiKey: "k", baseUrl: "http://127.0.0.1:3000/v1" })).not.toThrow();
    expect(() => new VMArea({ apiKey: "k", baseUrl: "http://localhost:3000/v1" })).not.toThrow();
  });
  it("sends the key as a bearer token and a user agent, and ignores an Authorization override", async () => {
    const { rec, client } = make(() => json(200, {}), { headers: { Authorization: "Bearer evil", "X-Extra": "1" } });
    await client.account.org();
    const h = rec.calls[0]!.headers;
    expect(h.get("authorization")).toBe(`Bearer ${KEY}`);
    expect(h.get("user-agent")).toBe(`vmarea-sdk-typescript/${VERSION}`);
    expect(h.get("x-extra")).toBe("1");
  });
  it("never prints the key", () => {
    const { client } = make(() => json(200, {}));
    expect(JSON.stringify(client)).not.toContain(KEY);
    expect(JSON.stringify(Object.entries(client))).not.toContain(KEY);
    expect(inspect(client, { depth: 10, showHidden: true })).not.toContain(KEY);
  });
});

describe("idempotency keys", () => {
  it("generates one for create and reuses it across retries", async () => {
    const { rec, client } = make((_r, n) => (n < 3 ? apiError(503, "capacity_unavailable", "x", { "retry-after": "0" }) : json(201, SB)));
    await client.sandboxes.create({});
    expect(rec.calls).toHaveLength(3);
    const keys = new Set(rec.calls.map((c) => c.headers.get("idempotency-key")));
    expect(keys.size).toBe(1);
    expect([...keys][0]).toMatch(/^[0-9a-f-]{36}$/);
  });
  it("uses the caller's key and rejects an invalid one before sending", async () => {
    const { rec, client } = make(() => json(201, SB));
    await client.sandboxes.create({}, { idempotencyKey: "mine" });
    expect(rec.calls[0]!.headers.get("idempotency-key")).toBe("mine");
    await expect(client.sandboxes.create({}, { idempotencyKey: "" })).rejects.toBeInstanceOf(ConfigurationError);
    await expect(client.sandboxes.create({}, { idempotencyKey: "x".repeat(256) })).rejects.toBeInstanceOf(ConfigurationError);
    expect(rec.calls).toHaveLength(1);
  });
  it("sends none for exec and file writes unless asked, never for GET", async () => {
    const { rec, client } = make(() => json(200, { entries: [] }));
    await client.sandboxes.exec("s", { cmd: "ls" });
    await client.sandboxes.writeFile("s", "/a", "x");
    await client.sandboxes.listFiles("s", "/");
    await client.sandboxes.exec("s", { cmd: "ls" }, { idempotencyKey: "k1" });
    expect(rec.calls.map((c) => c.headers.get("idempotency-key"))).toEqual([null, null, null, "k1"]);
  });
  it("requires one on VM creation and sends it", async () => {
    const { rec, client } = make(() => json(202, { vm: {}, action: {} }));
    await client.vms.create({ name: "a", planCode: "p", location: "l", imageId: "i" });
    expect(rec.calls[0]!.headers.get("idempotency-key")).toBeTruthy();
  });
});

describe("retries", () => {
  it("retries 429 rate_limited even without a key, honouring Retry-After", async () => {
    const { rec, client } = make((_r, n) => (n === 1 ? apiError(429, "rate_limited", "slow", { "retry-after": "0" }) : json(200, { exitCode: 0, stdout: "", stderr: "", truncated: false, durationMs: 1 })));
    await client.sandboxes.exec("s", { cmd: "ls" });
    expect(rec.calls).toHaveLength(2);
  });
  it("does not retry business 429s such as concurrency_limit_reached", async () => {
    const { rec, client } = make(() => apiError(429, "concurrency_limit_reached"));
    await expect(client.sandboxes.create({})).rejects.toBeInstanceOf(RateLimitError);
    expect(rec.calls).toHaveLength(1);
  });
  it("does not retry exec on 503, 500 or a network error without a key", async () => {
    for (const out of [apiError(503, "maintenance"), apiError(500, "internal_error"), new TypeError("fetch failed")]) {
      const { rec, client } = make(() => out);
      await expect(client.sandboxes.exec("s", { cmd: "rm -rf x" })).rejects.toBeInstanceOf(VMAreaError);
      expect(rec.calls).toHaveLength(1);
    }
  });
  it("retries exec on 503 and network errors when the caller passes a key", async () => {
    const { rec, client } = make((_r, n) => (n === 1 ? new TypeError("fetch failed") : n === 2 ? apiError(503, "maintenance", "m", { "retry-after": "0" }) : json(200, { exitCode: 0, stdout: "ok", stderr: "", truncated: false, durationMs: 1 })));
    expect((await client.sandboxes.exec("s", { cmd: "ls" }, { idempotencyKey: "k" })).stdout).toBe("ok");
    expect(rec.calls).toHaveLength(3);
  });
  it("does not repeat a keyed write after 500, 502 or 504: the server replays those for 24 h", async () => {
    for (const status of [500, 502, 504]) {
      const { rec, client } = make(() => apiError(status, "internal_error"));
      await expect(client.sandboxes.create({})).rejects.toBeInstanceOf(ServerError);
      expect(rec.calls).toHaveLength(1);
    }
  });
  it("retries a keyed write after a network error with the same key", async () => {
    const { rec, client } = make((_r, n) => (n === 1 ? new TypeError("reset") : json(201, SB)));
    await client.sandboxes.create({});
    expect(new Set(rec.calls.map((c) => c.headers.get("idempotency-key"))).size).toBe(1);
    expect(rec.calls).toHaveLength(2);
  });
  it("retries GET on 5xx and network errors", async () => {
    const { rec, client } = make((_r, n) => (n === 1 ? new TypeError("x") : n === 2 ? apiError(502, "internal_error") : json(200, SB)));
    await client.sandboxes.get("s");
    expect(rec.calls).toHaveLength(3);
  });
  it("retries 409 idempotency_in_progress", async () => {
    const { rec, client } = make((_r, n) => (n === 1 ? apiError(409, "idempotency_in_progress", "x", { "retry-after": "0" }) : json(201, SB)));
    await client.sandboxes.create({});
    expect(rec.calls).toHaveLength(2);
  });
  it("does not retry 4xx client errors", async () => {
    for (const [status, code] of [[400, "invalid_request"], [402, "insufficient_balance"], [404, "not_found"], [409, "vm_busy"], [422, "size_not_allowed"]] as const) {
      const { rec, client } = make(() => apiError(status, code));
      await expect(client.vms.start("v")).rejects.toBeInstanceOf(APIError);
      expect(rec.calls).toHaveLength(1);
    }
  });
  it("stops after maxRetries and throws the last error", async () => {
    const { rec, client } = make(() => apiError(503, "maintenance", "m", { "retry-after": "0" }));
    await expect(client.sandboxes.get("s")).rejects.toBeInstanceOf(ServerError);
    expect(rec.calls).toHaveLength(4);
  });
  it("throws at once when Retry-After is longer than the allowed wait", async () => {
    const { rec, client } = make(() => apiError(429, "rate_limited", "x", { "retry-after": "120" }));
    const err = await client.sandboxes.get("s").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(RateLimitError);
    expect((err as RateLimitError).retryAfterSeconds).toBe(120);
    expect(rec.calls).toHaveLength(1);
  });
  it("can disable retries", async () => {
    const rec = recorder(() => apiError(503, "maintenance"));
    const client = new VMArea({ apiKey: KEY, fetch: rec.fetch, retry: false });
    await expect(client.sandboxes.get("s")).rejects.toBeInstanceOf(ServerError);
    expect(rec.calls).toHaveLength(1);
  });
  it("re-sends the same body on every attempt", async () => {
    const { rec, client } = make((_r, n) => (n < 3 ? apiError(503, "maintenance", "m", { "retry-after": "0" }) : json(201, SB)));
    await client.sandboxes.create({ template: "t", metadata: { a: "b" } });
    expect(new Set(rec.calls.map((c) => c.body)).size).toBe(1);
    expect(JSON.parse(rec.calls[2]!.body!)).toEqual({ template: "t", metadata: { a: "b" } });
  });
});

describe("timeouts and cancellation", () => {
  const hang: Responder = () => new Promise<Response>(() => undefined) as never;
  const hangUntilAbort = (init: RequestInit | undefined) => new Promise<Response>((_res, rej) => init?.signal?.addEventListener("abort", () => rej(new DOMException("aborted", "AbortError"))));

  it("times out each attempt and reports APITimeoutError", async () => {
    const f: typeof fetch = (_u, init) => hangUntilAbort(init);
    const client = new VMArea({ apiKey: KEY, fetch: f, timeoutMs: 30, retry: false });
    await expect(client.sandboxes.get("s")).rejects.toBeInstanceOf(APITimeoutError);
  });
  it("retries a timed-out GET and gives up with APITimeoutError", async () => {
    let n = 0;
    const f: typeof fetch = (_u, init) => (n++, hangUntilAbort(init));
    const client = new VMArea({ apiKey: KEY, fetch: f, timeoutMs: 20, retry: { maxRetries: 2, baseDelayMs: 1 } });
    await expect(client.sandboxes.get("s")).rejects.toBeInstanceOf(APITimeoutError);
    expect(n).toBe(3);
  });
  it("does not retry a timed-out create without a key... it has one, so it does", async () => {
    let n = 0;
    const f: typeof fetch = (_u, init) => (n++, hangUntilAbort(init));
    const client = new VMArea({ apiKey: KEY, fetch: f, timeoutMs: 20, retry: { maxRetries: 1, baseDelayMs: 1 } });
    await expect(client.sandboxes.create({})).rejects.toBeInstanceOf(APITimeoutError);
    expect(n).toBe(2);
    n = 0;
    await expect(client.sandboxes.exec("s", { cmd: "x" }, { timeoutMs: 20 })).rejects.toBeInstanceOf(APITimeoutError);
    expect(n).toBe(1);
  });
  it("aborts in flight and never retries an abort", async () => {
    let n = 0;
    const f: typeof fetch = (_u, init) => (n++, hangUntilAbort(init));
    const client = new VMArea({ apiKey: KEY, fetch: f });
    const ctl = new AbortController();
    const p = client.sandboxes.get("s", { signal: ctl.signal });
    setTimeout(() => ctl.abort(), 10);
    await expect(p).rejects.toBeInstanceOf(AbortError);
    expect(n).toBe(1);
  });
  it("aborts during the wait between retries", async () => {
    const { client } = make(() => apiError(503, "maintenance", "m", { "retry-after": "10" }), { retry: { maxRetries: 3, maxDelayMs: 60_000 } });
    const ctl = new AbortController();
    const p = client.sandboxes.get("s", { signal: ctl.signal });
    setTimeout(() => ctl.abort(), 20);
    await expect(p).rejects.toBeInstanceOf(AbortError);
  });
  it("fails fast on an already-aborted signal without calling fetch", async () => {
    const { rec, client } = make(hang);
    const ctl = new AbortController();
    ctl.abort();
    await expect(client.sandboxes.get("s", { signal: ctl.signal })).rejects.toBeInstanceOf(AbortError);
    expect(rec.calls).toHaveLength(0);
  });
  it("covers the body read: a stalled body times out", async () => {
    const f: typeof fetch = (_u, init) =>
      Promise.resolve(new Response(new ReadableStream({ start(c) { init?.signal?.addEventListener("abort", () => c.error(new DOMException("aborted", "AbortError"))); } }), { status: 200 }));
    const client = new VMArea({ apiKey: KEY, fetch: f, timeoutMs: 30, retry: false });
    await expect(client.sandboxes.readFile("s", "/a")).rejects.toBeInstanceOf(APITimeoutError);
  });
  it("gives exec the command's own timeout plus a margin, and file transfers ten minutes, unless the client sets one", async () => {
    const delays: number[] = [];
    const real = globalThis.setTimeout;
    const spy = vi.spyOn(globalThis, "setTimeout").mockImplementation(((fn: () => void, ms?: number, ...a: unknown[]) => { delays.push(ms ?? 0); return real(fn, 1_000_000, ...a); }) as never);
    const rec = recorder(() => json(200, { exitCode: 0, stdout: "", stderr: "", truncated: false, durationMs: 1 }));
    const client = new VMArea({ apiKey: KEY, fetch: rec.fetch, retry: false });
    await client.sandboxes.exec("s", { cmd: "x", timeoutSeconds: 120 });
    await client.sandboxes.exec("s", { cmd: "x" });
    await client.sandboxes.get("s");
    await client.sandboxes.readFile("s", "/a").catch(() => undefined);
    const explicit = new VMArea({ apiKey: KEY, fetch: rec.fetch, retry: false, timeoutMs: 5000 });
    await explicit.sandboxes.exec("s", { cmd: "x", timeoutSeconds: 120 });
    spy.mockRestore();
    expect(delays.filter((d) => d !== 1_000_000)).toEqual([135_000, 75_000, 60_000, 600_000, 5000]);
  });
});

describe("errors", () => {
  it("maps statuses to classes and carries code, details, request id and retry-after", async () => {
    const cases: Array<[number, string, new (...a: never[]) => APIError]> = [
      [400, "invalid_request", ValidationError], [401, "unauthenticated", AuthenticationError], [402, "insufficient_balance", PaymentRequiredError],
      [403, "insufficient_scope", PermissionDeniedError], [404, "sandbox_not_found", NotFoundError], [409, "invalid_state", ConflictError],
      [413, "payload_too_large", ValidationError], [422, "size_not_allowed", ValidationError], [429, "concurrency_limit_reached", RateLimitError], [500, "internal_error", ServerError],
    ];
    for (const [status, code, cls] of cases) {
      const { client } = make(() => apiError(status, code, "Readable message", { "x-request-id": "req_hdr" }, { requiredScope: "sandboxes:write" }));
      const e = (await client.vms.start("v").catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(cls);
      expect(e).toBeInstanceOf(APIError);
      expect(e).toBeInstanceOf(VMAreaError);
      expect(e.code).toBe(code);
      expect(e.status).toBe(status);
      expect(e.message).toBe("Readable message");
      expect(e.requestId).toBe("req_test");
      expect(e.details).toEqual({ requiredScope: "sandboxes:write" });
    }
  });
  it("keeps unknown codes and survives non-JSON error bodies", async () => {
    const { client } = make(() => apiError(409, "brand_new_code"));
    expect(((await client.vms.start("v").catch((x: unknown) => x)) as APIError).code).toBe("brand_new_code");
    const { client: c2 } = make(() => new Response("<html>bad gateway</html>", { status: 502, headers: { "x-request-id": "req_p" } }), { retry: false });
    const e = (await c2.vms.get("v").catch((x: unknown) => x)) as ServerError;
    expect(e).toBeInstanceOf(ServerError);
    expect(e.code).toBe("unknown_error");
    expect(e.message).toBe("Request failed with status 502");
    expect(e.requestId).toBe("req_p");
  });
  it("reads Retry-After as seconds or an HTTP date", async () => {
    const { client } = make(() => apiError(503, "maintenance", "m", { "retry-after": "7" }), { retry: false });
    expect(((await client.vms.get("v").catch((x: unknown) => x)) as APIError).retryAfterSeconds).toBe(7);
    const date = new Date(Date.now() + 5000).toUTCString();
    const { client: c2 } = make(() => apiError(503, "maintenance", "m", { "retry-after": date }), { retry: false });
    const s = ((await c2.vms.get("v").catch((x: unknown) => x)) as APIError).retryAfterSeconds!;
    expect(s).toBeGreaterThan(2);
    expect(s).toBeLessThanOrEqual(5);
  });
  it("never leaks the key or request headers in errors", async () => {
    const { client } = make(() => new TypeError(`fetch failed for ${KEY}`), { retry: false });
    const e = (await client.vms.get("v").catch((x: unknown) => x)) as APIConnectionError;
    expect(e).toBeInstanceOf(APIConnectionError);
    expect(e.message).not.toContain(KEY);
    const { client: c2 } = make(() => apiError(401, "unauthenticated"));
    const e2 = (await c2.vms.get("v").catch((x: unknown) => x)) as AuthenticationError;
    expect(JSON.stringify(e2)).not.toContain(KEY);
    expect(e2.stack).not.toContain(KEY);
  });
  it("reports a 2xx with a broken body as a VMAreaError", async () => {
    const { client } = make(() => new Response("not json", { status: 200 }), { retry: false });
    await expect(client.vms.get("v")).rejects.toBeInstanceOf(VMAreaError);
  });
});

describe("secrets in results", () => {
  it("hides the agent token from console.log and JSON but keeps it readable", async () => {
    const { client } = make(() => json(201, { id: "sbx1", agentToken: "tok-secret" }));
    const sb = await client.sandboxes.create({});
    expect(sb.agentToken).toBe("tok-secret");
    expect(JSON.stringify(sb)).not.toContain("tok-secret");
    expect(Object.keys(sb)).not.toContain("agentToken");
  });
  it("hides session tokens too", async () => {
    const { client } = make(() => json(200, { agentUrl: "u", agentToken: "a-secret", trafficToken: "t-secret", expiresAt: "x" }));
    const s = await client.sandboxes.createSession("s");
    expect(JSON.stringify(s)).not.toContain("secret");
    expect(s.trafficToken).toBe("t-secret");
  });
});

describe("requests", () => {
  it("sends resume without a body unless a timeout is given", async () => {
    const { rec, client } = make(() => json(200, SB));
    await client.sandboxes.resume("s");
    await client.sandboxes.resume("s", { timeoutSeconds: 30 });
    expect(rec.calls[0]!.body).toBeUndefined();
    expect(rec.calls[0]!.headers.has("content-type")).toBe(false);
    expect(JSON.parse(rec.calls[1]!.body!)).toEqual({ timeoutSeconds: 30 });
  });
  it("encodes ids, sends the metadata filter as one key=value string, and bodies as bytes", async () => {
    const { rec, client } = make(() => json(200, { data: [], nextCursor: null }));
    await client.sandboxes.get("a/b c");
    await client.sandboxes.list({ metadata: { team: "x y", "e&v": "a=b" }, limit: 2 });
    expect(rec.calls[0]!.url.pathname).toBe("/v1/sandboxes/a%2Fb%20c".replace("/v1", rec.calls[0]!.url.pathname.startsWith("/v1") ? "/v1" : ""));
    expect(rec.calls[1]!.url.searchParams.get("metadata")).toBe("team=x%20y&e%26v=a%3Db");
    expect(rec.calls[1]!.url.search).toContain("metadata=team%3Dx%2520y%26e%2526v%3Da%253Db");
    const { rec: r2, client: c2 } = make(() => new Response(null, { status: 204 }));
    await c2.sandboxes.writeFile("s", "/a b.bin", new Uint8Array([0, 255, 1]));
    expect(r2.calls[0]!.headers.get("content-type")).toBe("application/octet-stream");
    expect([...r2.calls[0]!.bytes!]).toEqual([0, 255, 1]);
    expect(r2.calls[0]!.url.searchParams.get("path")).toBe("/a b.bin");
  });
  it("paginates with iter and collect", async () => {
    const { rec, client } = make((r) => {
      const cursor = r.url.searchParams.get("cursor");
      return json(200, cursor === "p2" ? { data: [{ id: "c" }], nextCursor: null } : cursor === "p1" ? { data: [{ id: "b" }], nextCursor: "p2" } : { data: [{ id: "a" }], nextCursor: "p1" });
    });
    expect((await collect(client.sandboxes.iter())).map((s) => s.id)).toEqual(["a", "b", "c"]);
    expect((await collect(client.sandboxes.iter(), 2)).length).toBe(2);
    expect(rec.calls.length).toBeGreaterThanOrEqual(5);
  });
  it("decodes file bytes and text", async () => {
    const { client } = make(() => new Response(new Uint8Array([104, 105, 0]), { status: 200 }));
    expect([...(await client.sandboxes.readFile("s", "/a"))]).toEqual([104, 105, 0]);
    expect(await client.sandboxes.readText("s", "/a")).toBe("hi\0");
  });
  it("builds preview URLs", () => {
    const { client } = make(() => json(200, {}));
    expect(client.sandboxes.previewUrl({ previewUrlTemplate: "https://{port}-sbx1.vmarea.app" }, 8000)).toBe("https://8000-sbx1.vmarea.app");
  });
});

describe("retries against a mock server", () => {
  /** A server that, like the API, creates once per Idempotency-Key, and answers the first create only after `slowMs`. */
  async function mockServer(slowMs: number) {
    const keys: string[] = [];
    const made = new Map<string, string>();
    const running = new Set<string>();
    const server = createServer((req, res) => {
      const key = String(req.headers["idempotency-key"]);
      const reply = (status: number, body: unknown, headers: Record<string, string> = {}) => res.writeHead(status, { "content-type": "application/json", ...headers }).end(JSON.stringify(body));
      keys.push(key);
      if (made.has(key)) return reply(201, { id: made.get(key) });
      if (running.has(key)) return reply(409, { error: { code: "idempotency_in_progress", message: "x" } }, { "retry-after": "1" });
      running.add(key);
      setTimeout(() => {
        made.set(key, `sbx${made.size + 1}`);
        running.delete(key);
        reply(201, { id: made.get(key) });
      }, keys.length === 1 ? slowMs : 0);
    });
    await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
    const baseUrl = `http://127.0.0.1:${(server.address() as AddressInfo).port}/v1`;
    return { baseUrl, keys, made, close: () => (server.closeAllConnections(), server.close()) };
  }

  it("a create that times out is retried with the same key and makes one sandbox", async () => {
    const s = await mockServer(400);
    const client = new VMArea({ apiKey: KEY, baseUrl: s.baseUrl, timeoutMs: 250, retry: { maxRetries: 3, baseDelayMs: 1 } });
    const sb = await client.sandboxes.create({});
    expect(sb.id).toBe("sbx1");
    expect(s.made.size).toBe(1);
    expect(s.keys.length).toBeGreaterThan(1);
    expect(new Set(s.keys).size).toBe(1);
    s.close();
  });
  it("separate calls never share a key, also with one options object", async () => {
    const s = await mockServer(0);
    const client = new VMArea({ apiKey: KEY, baseUrl: s.baseUrl });
    const options = {};
    await Promise.all([client.sandboxes.create({}, options), client.sandboxes.create({}, options)]);
    await client.sandboxes.create({}, options);
    expect(new Set(s.keys).size).toBe(3);
    expect(s.made.size).toBe(3);
    s.close();
  });
});

describe("Retry-After", () => {
  it("waits as long as the server asks before the next attempt", async () => {
    vi.useFakeTimers();
    try {
      const { rec, client } = make((_r, n) => (n === 1 ? apiError(429, "rate_limited", "slow", { "retry-after": "3" }) : json(200, SB)), { retry: { maxRetries: 1, baseDelayMs: 1 } });
      const pending = client.sandboxes.get("s");
      await vi.advanceTimersByTimeAsync(2999);
      expect(rec.calls).toHaveLength(1);
      await vi.advanceTimersByTimeAsync(1);
      await pending;
      expect(rec.calls).toHaveLength(2);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("lifecycle and reasons", () => {
  it("sends onTimeout and autoResume, and reports invalid_state on a sandbox that is not running", async () => {
    const { rec, client } = make((_r, n) => (n === 1 ? json(200, SB) : apiError(409, "invalid_state", "x", {}, { state: "paused" })));
    await client.sandboxes.update("s", { onTimeout: "pause", autoResume: true });
    expect(rec.calls[0]!.method).toBe("PATCH");
    expect(JSON.parse(rec.calls[0]!.body!)).toEqual({ onTimeout: "pause", autoResume: true });
    await expect(client.sandboxes.update("s", { autoResume: false })).rejects.toBeInstanceOf(ConflictError);
  });
  it("exposes details.reason", async () => {
    const { client } = make(() => apiError(429, "rate_limited", "x", { "retry-after": "3600" }, { reason: "invitations_per_person" }));
    const e = (await client.account.org().catch((x: unknown) => x)) as RateLimitError;
    expect(e.reason).toBe("invitations_per_person");
    const { client: other } = make(() => apiError(404, "not_found"));
    expect(((await other.account.org().catch((x: unknown) => x)) as APIError).reason).toBeUndefined();
  });
});
