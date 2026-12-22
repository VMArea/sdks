// Rate limits against a harness with a tiny bucket (6 requests per 3 seconds per organization): 429 mapping, Retry-After and safe retries.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { type APIError, RateLimitError, VMArea } from "../src/index.js";
import { type HarnessEnv, control, controlPlaneDir, newOrg, startHarness } from "./harness.js";

const available = controlPlaneDir() !== undefined;
let env: HarnessEnv;
let stop = (): void => undefined;

beforeAll(async () => {
  if (!available) return;
  ({ env, stop } = await startHarness({ HARNESS_RATE_LIMIT_MAX: "6", HARNESS_RATE_LIMIT_WINDOW: "3" }));
}, 240_000);
afterAll(() => stop());

const settle = () => new Promise((r) => setTimeout(r, 3200));

describe.skipIf(!available)("rate limits", () => {
  it("answers 429 rate_limited with Retry-After and the SDK reports RateLimitError", async () => {
    const c = new VMArea({ apiKey: (await newOrg(env)).apiKey, baseUrl: env.apiUrl, retry: false });
    await settle();
    const results = await Promise.allSettled(Array.from({ length: 12 }, () => c.sandboxes.limits()));
    const failed = results.filter((r): r is PromiseRejectedResult => r.status === "rejected").map((r) => r.reason as APIError);
    expect(results.filter((r) => r.status === "fulfilled").length).toBeGreaterThanOrEqual(1);
    expect(failed.length).toBeGreaterThanOrEqual(1);
    for (const e of failed) {
      expect(e).toBeInstanceOf(RateLimitError);
      expect(e.code).toBe("rate_limited");
      expect(e.status).toBe(429);
      expect(e.retryAfterSeconds).toBeGreaterThan(0);
      expect(e.retryAfterSeconds).toBeLessThanOrEqual(3);
    }
  });

  it("waits out Retry-After and succeeds, and never runs an exec twice", async () => {
    const org = await newOrg(env);
    const c = new VMArea({ apiKey: org.apiKey, baseUrl: env.apiUrl, retry: { maxRetries: 6, baseDelayMs: 50 } });
    await settle();
    const sb = await c.sandboxes.create({});
    const startsBefore = (await control<{ starts: unknown[] }>(env, "/agent/state")).starts.length;
    const t0 = Date.now();
    const outs = [];
    for (let i = 0; i < 10; i++) outs.push(await c.sandboxes.exec(sb.id, { cmd: `echo n${i}` }));
    expect(outs.map((o) => o.stdout)).toEqual(Array.from({ length: 10 }, (_, i) => `n${i}\n`));
    expect(Date.now() - t0).toBeGreaterThan(1500);
    expect((await control<{ starts: unknown[] }>(env, "/agent/state")).starts.length - startsBefore).toBe(10);
  }, 60_000);

  it("stops at once when Retry-After is longer than the client allows", async () => {
    const c = new VMArea({ apiKey: (await newOrg(env)).apiKey, baseUrl: env.apiUrl, retry: { maxRetries: 5, maxDelayMs: 100 } });
    await settle();
    const t0 = Date.now();
    const results = await Promise.allSettled(Array.from({ length: 12 }, () => c.sandboxes.limits()));
    expect(results.some((r) => r.status === "rejected" && r.reason instanceof RateLimitError)).toBe(true);
    expect(Date.now() - t0).toBeLessThan(2500);
  });
});
