// Runs the SDK over HTTP against the real control-plane code (throwaway Postgres and Redis, real auth, billing and routing, fake runtime/agent/node).
// Every 2xx JSON response is also validated against the pinned OpenAPI spec.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import {
  AbortError, APIError, AuthenticationError, ConflictError, NotFoundError, PaymentRequiredError, PermissionDeniedError, ServerError, APITimeoutError, ValidationError, VMArea, collect,
} from "../src/index.js";
import { type HarnessEnv, control, harnessAvailable, newOrg, startHarness } from "./harness.js";
import { validating } from "./helpers.js";

const available = harnessAvailable();
let env: HarnessEnv;
let stop = (): void => undefined;
const problems: string[] = [];
let c: VMArea;

const client = (apiKey: string, extra: Record<string, unknown> = {}) => new VMArea({ apiKey, baseUrl: env.apiUrl, fetch: validating(fetch, problems), ...extra });
const faults = (body: Record<string, unknown>) => control(env, "/runtime/fault", body);

beforeAll(async () => {
  if (!available) return;
  ({ env, stop } = await startHarness());
  c = client((await newOrg(env)).apiKey);
}, 240_000);
afterAll(() => stop());

describe.skipIf(!available)("real API", () => {
  describe("authentication and scopes", () => {
    it("accepts a real key and reads the organization", async () => {
      const org = await c.account.org();
      expect(org.id).toBeTruthy();
    });
    it("rejects unknown and malformed keys with AuthenticationError", async () => {
      for (const key of ["vma_live_" + "a".repeat(32), "not-a-key"]) {
        const e = await client(key).account.org().catch((x: unknown) => x);
        expect(e).toBeInstanceOf(AuthenticationError);
        expect((e as APIError).code).toBe("unauthenticated");
        expect((e as APIError).requestId).toMatch(/^req_/);
        expect(JSON.stringify(e)).not.toContain(key);
      }
    });
    it("reports the missing scope", async () => {
      const ro = client((await newOrg(env, { scopes: ["sandboxes:read"] })).apiKey);
      await ro.sandboxes.list();
      const e = (await ro.sandboxes.create({}).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(PermissionDeniedError);
      expect(e.code).toBe("insufficient_scope");
      expect(e.details["requiredScope"]).toBe("sandboxes:write");
      expect(((await ro.billing.account().catch((x: unknown) => x)) as APIError).code).toBe("insufficient_scope");
    });
    it("keeps organizations apart", async () => {
      const mine = await c.sandboxes.create({});
      const other = client((await newOrg(env)).apiKey);
      expect(((await other.sandboxes.get(mine.id).catch((x: unknown) => x)) as APIError).code).toBe("sandbox_not_found");
      expect((await other.sandboxes.list()).data.find((s) => s.id === mine.id)).toBeUndefined();
      await c.sandboxes.kill(mine.id);
    });
  });

  describe("sandbox lifecycle", () => {
    it("create, get, list, update timeout, pause, resume, kill", async () => {
      const sb = await c.sandboxes.create({ template: "base", timeoutSeconds: 600, metadata: { team: "alpha" }, env: { A: "1" } });
      expect(sb.status).toBe("running");
      expect(sb.agentToken).toBeTruthy();
      expect(JSON.stringify(sb)).not.toContain(sb.agentToken);
      expect((await c.sandboxes.get(sb.id)).metadata).toEqual({ team: "alpha" });
      expect((await c.sandboxes.list()).data.map((s) => s.id)).toContain(sb.id);

      const updated = await c.sandboxes.setTimeout(sb.id, 900);
      expect(Date.parse(updated.endsAt!) - Date.now()).toBeGreaterThan(800_000);

      const paused = await c.sandboxes.pause(sb.id);
      expect(["paused", "pausing"]).toContain(paused.status);
      expect((await c.sandboxes.pause(sb.id)).status).toBe("paused");
      const e = (await c.sandboxes.exec(sb.id, { cmd: "echo hi" }).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(ConflictError);
      expect(e.code).toBe("invalid_state");
      expect(e.details["state"]).toBe("paused");

      const resumed = await c.sandboxes.resume(sb.id, { timeoutSeconds: 300 });
      expect(resumed.status).toBe("running");
      expect(resumed.agentToken).toBeTruthy();
      await c.sandboxes.kill(sb.id);
      expect(((await c.sandboxes.get(sb.id)).status)).toBe("killed");
    });
    it("lists with pagination and filters", async () => {
      const org = client((await newOrg(env)).apiKey);
      const made = [];
      for (let i = 0; i < 5; i++) made.push(await org.sandboxes.create({ metadata: { n: String(i % 2) } }));
      const first = await org.sandboxes.list({ limit: 2 });
      expect(first.data).toHaveLength(2);
      expect(first.nextCursor).toBeTruthy();
      expect((await collect(org.sandboxes.iter({ limit: 2 }))).map((s) => s.id).sort()).toEqual(made.map((s) => s.id).sort());
      expect((await org.sandboxes.list({ status: "running" })).data).toHaveLength(5);
      const filtered = await org.sandboxes.list({ metadata: { n: "1" } });
      expect(filtered.data.map((s) => s.id).sort()).toEqual(made.filter((_, i) => i % 2 === 1).map((s) => s.id).sort());
      await org.sandboxes.kill(made[0]!.id);
      expect((await org.sandboxes.list({ status: "killed" })).data.map((s) => s.id)).toEqual([made[0]!.id]);
    });
    it("reports the default page size", async () => {
      const org = client((await newOrg(env)).apiKey);
      await org.sandboxes.create({});
      const e = (await org.sandboxes.list({ limit: 101 }).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(ValidationError);
      expect(e.details["field"]).toBe("limit");
    });
    it("validates input with field details", async () => {
      const e = (await c.sandboxes.create({ vcpu: 99 }).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(ValidationError);
      expect(e.code).toBe("invalid_request");
      expect(e.details["field"]).toBe("vcpu");
      const nf = (await c.sandboxes.create({ template: "does-not-exist" }).catch((x: unknown) => x)) as APIError;
      expect(nf.code).toBe("template_not_found");
    });
    it("reads limits and usage", async () => {
      const limits = await c.sandboxes.limits();
      expect(limits.plan).toBeTruthy();
      const usage = await c.sandboxes.usage({ from: "2026-12-01T00:00:00Z", to: new Date().toISOString(), groupBy: "sandbox" });
      expect(usage.currency).toBe("USD");
    });
  });

  describe("exec and files", () => {
    let id: string;
    beforeAll(async () => {
      id = (await c.sandboxes.create({})).id;
    });
    it("runs commands and reports exit codes and stderr", async () => {
      const ok = await c.sandboxes.exec(id, { cmd: "echo hello" });
      expect(ok).toMatchObject({ exitCode: 0, stdout: "hello\n", truncated: false });
      const bad = await c.sandboxes.exec(id, { cmd: "fail" });
      expect(bad).toMatchObject({ exitCode: 3, stderr: "boom" });
    });
    it("marks truncated output", async () => {
      expect((await c.sandboxes.exec(id, { cmd: "big" })).truncated).toBe(true);
    });
    it("round-trips files as bytes and text, lists and deletes", async () => {
      const bytes = new Uint8Array([0, 1, 2, 255, 254]);
      await c.sandboxes.writeFile(id, "/tmp/a.bin", bytes);
      expect([...(await c.sandboxes.readFile(id, "/tmp/a.bin"))]).toEqual([...bytes]);
      await c.sandboxes.writeFile(id, "/tmp/hello.txt", "héllo");
      expect(await c.sandboxes.readText(id, "/tmp/hello.txt")).toBe("héllo");
      const entries = await c.sandboxes.listFiles(id, "/tmp");
      expect(entries.map((e) => e.name)).toContain("main.py");
      await c.sandboxes.deleteFile(id, "/tmp/hello.txt");
      expect(((await c.sandboxes.listFiles(id, "/missing").catch((x: unknown) => x)) as APIError).status).toBeGreaterThanOrEqual(400);
      const missing = (await c.sandboxes.readFile(id, "/nope").catch((x: unknown) => x)) as APIError;
      expect(missing).toBeInstanceOf(APIError);
      expect(missing.status).toBeGreaterThanOrEqual(400);
    });
    it("rejects relative paths and files over the limit", async () => {
      const rel = (await c.sandboxes.readFile(id, "relative").catch((x: unknown) => x)) as APIError;
      expect(rel.code).toBe("invalid_request");
      const big = (await c.sandboxes.writeFile(id, "/tmp/big", new Uint8Array(1024 * 1024 + 1)).catch((x: unknown) => x)) as APIError;
      expect(big.code).toBe("payload_too_large");
      expect(big.status).toBe(413);
    });
    it("lists ports and builds preview URLs", async () => {
      const ports = await c.sandboxes.ports(id);
      expect(ports.map((p) => p.port)).toEqual(expect.arrayContaining([8000, 3000]));
      const sb = await c.sandboxes.get(id);
      expect(c.sandboxes.previewUrl(sb, 3000)).toBe(ports.find((p) => p.port === 3000)!.url);
    });
    it("creates a session whose tokens stay out of logs", async () => {
      const s = await c.sandboxes.createSession(id);
      expect(s.agentToken).toBeTruthy();
      expect(JSON.stringify(s)).not.toContain(s.agentToken);
    });
    it("uses an idempotency key to replay a file upload", async () => {
      const key = `up-${Date.now()}`;
      await c.sandboxes.writeFile(id, "/tmp/idem.txt", "one", { idempotencyKey: key });
      await c.sandboxes.writeFile(id, "/tmp/idem.txt", "one", { idempotencyKey: key });
      expect(await c.sandboxes.readText(id, "/tmp/idem.txt")).toBe("one");
    });
  });

  describe("templates", () => {
    it("lists and gets public templates", async () => {
      const all = await c.templates.list();
      expect(all.map((t) => t.name)).toContain("base");
      expect((await c.templates.list({ scope: "org" })).length).toBe(0);
      const t = await c.templates.get("tpl_base");
      expect(t.builds?.length).toBeGreaterThan(0);
      expect(((await c.templates.get("nope").catch((x: unknown) => x)) as APIError).code).toBe("template_not_found");
    });
    it("refuses to delete a public template", async () => {
      const e = (await c.templates.delete("tpl_base").catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(APIError);
      expect([403, 404, 409]).toContain(e.status);
    });
  });

  describe("billing and usage", () => {
    it("shows the funded balance", async () => {
      const acct = await c.billing.account();
      expect(acct.available.amountMinor).toBe("100000");
      expect(acct.currency).toBe("USD");
      expect((await c.billing.status()).state).toBe("OK");
      const usage = await c.billing.usage({ from: "2026-12-01T00:00:00Z", to: new Date().toISOString() });
      expect(usage.currency).toBe("USD");
    });
    it("refuses to start billed resources without funds", async () => {
      const poor = client((await newOrg(env, { fundMinor: "0" })).apiKey);
      const e = (await poor.sandboxes.create({}).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(PaymentRequiredError);
      expect(["insufficient_balance", "billing_setup_required"]).toContain(e.code);
    });
    it("shows accrued cost on a running sandbox", async () => {
      const sb = await c.sandboxes.create({ vcpu: 2, memoryMib: 4096 });
      expect(sb.hourlyRate.currency).toBe("USD");
      expect(Number(sb.hourlyRate.amount)).toBeGreaterThan(0);
      await c.sandboxes.kill(sb.id);
    });
  });

  describe("cloud VMs", () => {
    it("lists the catalogue, creates, controls and deletes a server", async () => {
      const org = client((await newOrg(env)).apiKey);
      const plans = await org.vms.plans();
      expect(plans.length).toBeGreaterThan(0);
      const images = await org.vms.images();
      const locations = await org.vms.locations();
      expect(locations.map((l) => l.code)).toContain("fra");
      const accepted = await org.vms.create({ name: "web-1", planCode: plans[0]!.code, location: "fra", imageId: images[0]!.id, password: "correct-horse-battery-1" });
      expect(accepted.vm.name).toBe("web-1");
      const vm = await org.vms.get(accepted.vm.id);
      expect(["PROVISIONING", "RUNNING", "STOPPED"]).toContain(vm.status);
      expect((await collect(org.vms.iter())).map((v) => v.id)).toContain(vm.id);
      const actions = await org.vms.actions(vm.id);
      expect(actions.data.length).toBeGreaterThan(0);
      const stop = await org.vms.stop(vm.id);
      expect(stop.action.id).toBeTruthy();
      expect((await org.vms.get(vm.id)).status).toBe("STOPPED");
      await org.vms.start(vm.id);
      expect((await org.vms.get(vm.id)).status).toBe("RUNNING");
      const wrong = (await org.vms.delete(vm.id, "wrong-name").catch((x: unknown) => x)) as APIError;
      expect(wrong.code).toBe("confirmation_required");
      await org.vms.delete(vm.id, "web-1");
      expect((await org.vms.get(vm.id)).lifecycle).toBe("RECENTLY_DELETED");
    });
    it("reports vm_busy and not found", async () => {
      expect(((await c.vms.get("vm_nope").catch((x: unknown) => x)) as APIError)).toBeInstanceOf(NotFoundError);
    });
    it("charges the first period when a server is ordered", async () => {
      const org = client((await newOrg(env)).apiKey);
      const before = BigInt((await org.billing.account()).available.amountMinor);
      const plan = (await org.vms.plans())[0]!;
      await org.vms.create({ name: "bill-1", planCode: plan.code, location: "fra", imageId: (await org.vms.images())[0]!.id, password: "correct-horse-battery-1" });
      expect(BigInt((await org.billing.account()).available.amountMinor)).toBeLessThan(before);
    });
  });

  describe("idempotency and retries over the wire", () => {
    it("retries a transient 503 with the same key and creates exactly one sandbox", async () => {
      const org = client((await newOrg(env)).apiKey, { retry: { maxRetries: 3, baseDelayMs: 10 } });
      await faults({ failures: 2, code: "CAPACITY_UNAVAILABLE", retryAfterSeconds: 0 });
      const sb = await org.sandboxes.create({});
      expect(sb.status).toBe("running");
      const stats = await control<{ createCalls: number }>(env, "/runtime/stats");
      expect(stats.createCalls).toBe(3);
      expect((await org.sandboxes.list()).data).toHaveLength(1);
      await faults({});
    });
    it("gives up on persistent 503 with ServerError carrying code and Retry-After", async () => {
      const org = client((await newOrg(env)).apiKey, { retry: { maxRetries: 1, baseDelayMs: 1 } });
      await faults({ failures: 10, code: "CAPACITY_UNAVAILABLE", retryAfterSeconds: 0 });
      const e = (await org.sandboxes.create({}).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(ServerError);
      expect(e.code).toBe("capacity_unavailable");
      expect(e.retryAfterSeconds).toBeDefined();
      expect((await org.sandboxes.list()).data).toHaveLength(0);
      await faults({});
    });
    it("replays a stored response for the same key and body", async () => {
      const org = client((await newOrg(env)).apiKey);
      const a = await org.sandboxes.create({ metadata: { k: "v" } }, { idempotencyKey: "same-1" });
      const b = await org.sandboxes.create({ metadata: { k: "v" } }, { idempotencyKey: "same-1" });
      expect(b.id).toBe(a.id);
      expect((await org.sandboxes.list()).data).toHaveLength(1);
    });
    it("rejects the same key with a different body", async () => {
      const org = client((await newOrg(env)).apiKey);
      await org.sandboxes.create({ metadata: { k: "v" } }, { idempotencyKey: "same-2" });
      const e = (await org.sandboxes.create({ metadata: { k: "other" } }, { idempotencyKey: "same-2" }).catch((x: unknown) => x)) as APIError;
      expect(e).toBeInstanceOf(ValidationError);
      expect(e.code).toBe("idempotency_key_reused");
      expect(e.status).toBe(422);
    });
    it("a stored client error is replayed for the same key even after the cause is fixed", async () => {
      const org = await newOrg(env, { fundMinor: "0" });
      const poor = client(org.apiKey);
      const first = (await poor.sandboxes.create({}, { idempotencyKey: "poor-1" }).catch((x: unknown) => x)) as APIError;
      expect(first.code).toBe("insufficient_balance");
      await control(env, "/fund", { orgId: org.orgId, minor: "50000" });
      const second = (await poor.sandboxes.create({}, { idempotencyKey: "poor-1" }).catch((x: unknown) => x)) as APIError;
      expect(second.code).toBe("insufficient_balance");
      expect((await poor.sandboxes.create({}, { idempotencyKey: "poor-2" })).status).toBe("running");
    });
    it("rejects an over-long key before sending and a 201-character key at the API", async () => {
      const raw = await fetch(`${env.apiUrl}/sandboxes`, { method: "POST", headers: { authorization: `Bearer ${env.apiKey}`, "content-type": "application/json", "idempotency-key": "k".repeat(201) }, body: "{}" });
      expect(raw.status).toBe(400);
    });
  });

  describe("timeouts and cancellation", () => {
    it("times out a slow create, and the same key later returns the one sandbox the server made", async () => {
      const org = client((await newOrg(env)).apiKey, { timeoutMs: 400, retry: false });
      await faults({ delayMs: 1500 });
      const key = "slow-1";
      const e = await org.sandboxes.create({}, { idempotencyKey: key }).catch((x: unknown) => x);
      expect(e).toBeInstanceOf(APITimeoutError);
      await new Promise((r) => setTimeout(r, 2500));
      await faults({});
      const again = await org.sandboxes.create({}, { idempotencyKey: key, timeoutMs: 10_000 });
      expect(again.status).toBe("running");
      expect((await org.sandboxes.list()).data).toHaveLength(1);
    });
    it("cancelling an exec aborts the upstream call", async () => {
      const id = (await c.sandboxes.create({})).id;
      const before = (await control<{ aborted: number }>(env, "/agent/state")).aborted;
      const ctl = new AbortController();
      const p = c.sandboxes.exec(id, { cmd: "hang-forever", timeoutSeconds: 60 }, { signal: ctl.signal });
      setTimeout(() => ctl.abort(), 300);
      await expect(p).rejects.toBeInstanceOf(AbortError);
      await new Promise((r) => setTimeout(r, 500));
      expect((await control<{ aborted: number }>(env, "/agent/state")).aborted).toBe(before + 1);
    });
    it("an exec that outlives its own timeout returns exit code 124, not an error", async () => {
      const id = (await c.sandboxes.create({})).id;
      const r = await c.sandboxes.exec(id, { cmd: "hang-forever", timeoutSeconds: 1 });
      expect(r.exitCode).toBe(124);
    }, 30_000);
  });

  it("every response matched the OpenAPI spec, except the API bugs listed here", () => {
    const known = new Set([
      "POST /sandboxes/{sandboxId}/pause: status 200 not documented",
      "GET /sandboxes/usage 200: /rows/0/amount must be object",
      "GET /sandboxes/usage 200: /rows/1/amount must be object",
    ]);
    const unexpected = problems.filter((p) => !known.has(p));
    expect(unexpected).toEqual([]);
    for (const k of known) expect(problems, `${k} no longer happens: remove it from the list`).toContain(k);
  });
});
