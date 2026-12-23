// Runs the SDK against the control-plane browser stack (real API, database, queues and billing; stub sandbox engine and cards). Needs VMAREA_STACK_ENV, written by integration/browser-stack.sh.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { type APIError, ConflictError, NotFoundError, PaymentRequiredError, ValidationError, VMArea } from "../src/index.js";
import { validating } from "./helpers.js";

interface StackEnv {
  apiUrl: string;
  controlUrl: string;
  apiKey: string;
  orgId: string;
  bare: Array<{ apiKey: string; orgId: string }>;
}

const file = process.env["VMAREA_STACK_ENV"];
const env = file ? (JSON.parse(readFileSync(file, "utf8")) as StackEnv) : undefined;
const problems: string[] = [];
const client = (apiKey: string, extra: Record<string, unknown> = {}) => new VMArea({ apiKey, baseUrl: env!.apiUrl, fetch: validating(fetch, problems), ...extra });

describe.skipIf(!env)("browser stack", () => {
  it("filters the sandbox list by one metadata string", async () => {
    const c = client(env!.apiKey);
    const sb = await c.sandboxes.create({ template: "base", metadata: { team: "web", env: "a b&c" } });
    expect((await c.sandboxes.list({ metadata: { team: "web", env: "a b&c" } })).data.map((s) => s.id)).toContain(sb.id);
    expect((await c.sandboxes.list({ metadata: { team: "web", env: "other" } })).data.map((s) => s.id)).not.toContain(sb.id);
    await c.sandboxes.kill(sb.id);
  });

  it("pauses, resumes without a body, runs a command and no longer serves a killed sandbox as live", async () => {
    const c = client(env!.apiKey);
    const sb = await c.sandboxes.create({ template: "base", timeoutSeconds: 300 });
    expect(["pausing", "paused"]).toContain((await c.sandboxes.pause(sb.id)).status);
    const resumed = await c.sandboxes.resume(sb.id);
    expect(resumed.status).toBe("running");
    expect((await c.sandboxes.exec(sb.id, { cmd: "echo hi" })).stdout).toBe("hi\n");
    await c.sandboxes.kill(sb.id);
    const after = await c.sandboxes.get(sb.id).catch((x: unknown) => x);
    if (after instanceof NotFoundError) expect(after.code).toBe("sandbox_not_found");
    else expect((after as { status: string }).status).toBe("killed");
    expect((await c.sandboxes.list()).data.map((s) => s.id)).not.toContain(sb.id);
  });

  it("reports sandbox usage amounts as money objects", async () => {
    const c = client(env!.apiKey);
    const sb = await c.sandboxes.create({ template: "base" });
    await c.sandboxes.kill(sb.id);
    const usage = await c.sandboxes.usage({ from: "2026-12-01T00:00:00Z", to: "2027-01-01T00:00:00Z", groupBy: "day" });
    expect(usage.total).toEqual({ currency: "USD", amount: expect.stringMatching(/^\d+(\.\d+)?$/) });
    expect(usage.rows[0]!.amount).toEqual({ currency: "USD", amount: expect.any(String) });
  });

  it("replays a create with the same key, refuses a different body, and frees the key after a 402", async () => {
    const c = client(env!.apiKey);
    const first = await c.sandboxes.create({ template: "base" }, { idempotencyKey: "stack-replay" });
    expect((await c.sandboxes.create({ template: "base" }, { idempotencyKey: "stack-replay" })).id).toBe(first.id);
    const e = (await c.sandboxes.create({ template: "code-interpreter" }, { idempotencyKey: "stack-replay" }).catch((x: unknown) => x)) as APIError;
    expect(e).toBeInstanceOf(ValidationError);
    expect(e.code).toBe("idempotency_key_reused");
    await c.sandboxes.kill(first.id);

    const org = env!.bare[0]!;
    const bare = client(org.apiKey);
    const refused = (await bare.sandboxes.create({ template: "base" }, { idempotencyKey: "stack-card" }).catch((x: unknown) => x)) as APIError;
    expect(refused).toBeInstanceOf(PaymentRequiredError);
    expect(refused.code).toBe("card_verification_required");
    const card = await fetch(`${env!.controlUrl}/card`, { method: "POST", body: JSON.stringify({ orgId: org.orgId }) });
    expect(card.ok).toBe(true);
    const funds = await fetch(`${env!.controlUrl}/credit`, { method: "POST", body: JSON.stringify({ orgId: org.orgId, minor: "5000" }) });
    expect(funds.ok).toBe(true);
    const created = await bare.sandboxes.create({ template: "base" }, { idempotencyKey: "stack-card" });
    expect(created.status).toBe("running");
    await bare.sandboxes.kill(created.id);
  });

  it("changes onTimeout and autoResume on a running sandbox only", async () => {
    const c = client(env!.apiKey);
    const sb = await c.sandboxes.create({ template: "base" });
    expect(await c.sandboxes.update(sb.id, { onTimeout: "pause", autoResume: true })).toMatchObject({ onTimeout: "pause", autoResume: true });
    await c.sandboxes.pause(sb.id);
    await expect.poll(async () => (await c.sandboxes.get(sb.id)).status).toBe("paused");
    const e = (await c.sandboxes.update(sb.id, { onTimeout: "kill" }).catch((x: unknown) => x)) as APIError;
    expect(e).toBeInstanceOf(ConflictError);
    expect(e.code).toBe("invalid_state");
    await c.sandboxes.kill(sb.id);
  });

  it("binds an idempotency key to method and path", async () => {
    const c = client(env!.apiKey);
    const sb = await c.sandboxes.create({ template: "base" }, { idempotencyKey: "stack-path" });
    const e = (await c.sandboxes.pause(sb.id, { idempotencyKey: "stack-path" }).catch((x: unknown) => x)) as APIError;
    expect(e).toBeInstanceOf(ValidationError);
    expect(e.code).toBe("idempotency_key_reused");
    await c.sandboxes.kill(sb.id);
  });

  it("lists spend caps as { data: [] }", async () => {
    expect(await client(env!.apiKey).billing.spendCaps()).toEqual({ data: [] });
  });

  it("answers every call with a body the spec describes", () => {
    expect(problems).toEqual([]);
  });
});
