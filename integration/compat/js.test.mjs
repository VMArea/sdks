// Runs the official compatible JavaScript package against the compat endpoints of the real API code (fake runtime and agent).
// Calls that go to the sandbox itself (commands, files) reach the fake guest agent, so they prove the client side of the compat promise only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, before, describe, it } from "node:test";
import { AuthenticationError, Sandbox, SandboxError, SandboxNotFoundError } from "e2b";

const path = process.env.VMAREA_TEST_ENV;
const env = path ? JSON.parse(readFileSync(path, "utf8")) : undefined;
const control = async (p, body = {}) => (await fetch(env.controlUrl + p, { method: "POST", body: JSON.stringify(body) })).json();
let cfg;
const created = [];
const make = async (opts = {}) => {
  const s = await Sandbox.create("base", { ...cfg, ...opts });
  created.push(s.sandboxId);
  return s;
};

describe("compatible JavaScript SDK against the compat API", { skip: !env && "set VMAREA_TEST_ENV (integration/run.sh)" }, () => {
  before(async () => {
    const org = await control("/org");
    cfg = { apiKey: org.apiKey, apiUrl: env.compatUrl, sandboxUrl: env.agentUrl, requestTimeoutMs: 10000 };
  });

  afterEach(async () => {
    for (const id of created.splice(0)) await Sandbox.kill(id, cfg).catch(() => undefined);
  });

  it("creates, describes, lists and times out a sandbox", async () => {
    const s = await make({ timeoutMs: 120000, metadata: { team: "x" } });
    assert.match(s.sandboxId, /^sbx/);
    assert.equal(s.sandboxDomain, "vmarea.app");
    const info = await Sandbox.getInfo(s.sandboxId, cfg);
    assert.equal(info.state, "running");
    assert.deepEqual(info.metadata, { team: "x" });
    assert.equal(info.cpuCount, 2);
    const ids = (await Sandbox.list(cfg).nextItems()).map((i) => i.sandboxId);
    assert.ok(ids.includes(s.sandboxId));
    await Sandbox.setTimeout(s.sandboxId, 300000, cfg);
    const after = await Sandbox.getInfo(s.sandboxId, cfg);
    assert.ok(Date.parse(after.endAt) - Date.now() > 200000);
  });

  it("filters the list by state and metadata, and pages with a token", async () => {
    const a = await make({ metadata: { grp: "one" } });
    await make({ metadata: { grp: "two" } });
    const byMeta = await Sandbox.list({ ...cfg, query: { metadata: { grp: "one" } } }).nextItems();
    assert.deepEqual(byMeta.map((i) => i.sandboxId), [a.sandboxId]);
    const p = Sandbox.list({ ...cfg, limit: 1 });
    assert.equal((await p.nextItems()).length, 1);
    assert.equal(p.hasNext, true);
    assert.ok(p.nextToken);
  });

  it("pauses and resumes through connect", async () => {
    const s = await make();
    assert.equal(await Sandbox.pause(s.sandboxId, cfg), true);
    assert.equal((await Sandbox.getInfo(s.sandboxId, cfg)).state, "paused");
    const again = await Sandbox.connect(s.sandboxId, { ...cfg, timeoutMs: 60000 });
    assert.equal(again.sandboxId, s.sandboxId);
    assert.equal((await Sandbox.getInfo(s.sandboxId, cfg)).state, "running");
  });

  it("kills, and kill of an unknown sandbox returns false", async () => {
    const s = await make();
    assert.equal(await Sandbox.kill(s.sandboxId, cfg), true);
    assert.equal(await Sandbox.kill("nope", cfg), false);
    assert.ok(!(await Sandbox.list(cfg).nextItems()).some((i) => i.sandboxId === s.sandboxId));
  });

  it("maps errors to the SDK classes", async () => {
    await assert.rejects(Sandbox.create("base", { ...cfg, apiKey: "bad_key_value" }), AuthenticationError);
    await assert.rejects(Sandbox.create("does-not-exist", cfg), (e) => e instanceof SandboxError && /template does not exist/.test(e.message));
    await assert.rejects(Sandbox.connect("nope", cfg), SandboxNotFoundError);
    const s = await make();
    await Sandbox.pause(s.sandboxId, cfg);
    await assert.rejects(Sandbox.setTimeout(s.sandboxId, 1000, cfg), SandboxError);
  });

  it("accepts network, secure and lifecycle options", async () => {
    await make({ network: { allowOut: ["1.1.1.1"], denyOut: ["0.0.0.0/0"] } });
    await make({ secure: true });
    await make({ lifecycle: { onTimeout: "pause", autoResume: true } });
    await make({ allowInternetAccess: false, envs: { A: "1" } });
  });

  it("runs commands and lists files through the guest agent (fake agent: JSON protocol only)", async () => {
    const s = await make();
    const r = await s.commands.run("echo hello");
    assert.equal(r.stdout, "hello\n");
    assert.equal(r.exitCode, 0);
    assert.deepEqual((await s.files.list("/tmp")).map((e) => e.name), ["main.py", "src", "link"]);
    assert.equal(s.getHost(3000), `3000-${s.sandboxId}.vmarea.app`);
  });

  describe("known gaps, asserted so they are noticed when fixed", () => {
    it("snapshots are not available (404 not_available)", async () => {
      const s = await make();
      await assert.rejects(s.createSnapshot(), (e) => e instanceof SandboxError || e instanceof SandboxNotFoundError);
    });

    it("API BUG: getInfo of a killed sandbox returns state running instead of 404", async () => {
      const s = await make();
      await Sandbox.kill(s.sandboxId, cfg);
      const info = await Sandbox.getInfo(s.sandboxId, cfg);
      assert.equal(info.state, "running", "the API now answers 404 for killed sandboxes: remove this test and the README caveat");
    });

    it("FAKE AGENT: isRunning needs GET /health, which the fake agent does not serve", async () => {
      const s = await make();
      await assert.rejects(s.isRunning());
    });

    it("FAKE AGENT: file upload sends multipart/form-data, which the fake agent stores raw", async () => {
      const s = await make();
      await s.files.write("/tmp/a.txt", "hello");
      const back = await s.files.read("/tmp/a.txt");
      assert.match(back, /Content-Disposition: form-data/);
    });
  });
});
