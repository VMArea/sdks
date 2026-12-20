// Contract tests: the SDK against a Prism mock of the pinned OpenAPI spec.
import { describe, expect, it } from "vitest";
import { VMArea } from "../src/index.js";

const c = new VMArea({ apiKey: "vma_live_test", baseUrl: "http://127.0.0.1:4010", retry: false });

describe("contract (Prism mock)", () => {
  it("lists sandboxes", async () => {
    const page = await c.sandboxes.list();
    expect(Array.isArray(page.data)).toBe(true);
    expect(page.data[0]?.previewUrlTemplate).toContain("{port}");
  });
  it("gets a sandbox and builds a preview URL", async () => {
    const sb = await c.sandboxes.get("i3k9x0q2m4t7v1c8b6n5");
    expect(c.sandboxes.previewUrl(sb, 8000)).not.toContain("{port}");
  });
  it("execs a command", async () => {
    const r = await c.sandboxes.exec("i3k9x0q2m4t7v1c8b6n5", { cmd: "echo 4" });
    expect(typeof r.exitCode).toBe("number");
  });
  it("lists files and ports", async () => {
    expect((await c.sandboxes.listFiles("i3k9x0q2m4t7v1c8b6n5", "/home/user")).entries.length).toBeGreaterThan(0);
    expect((await c.sandboxes.ports("i3k9x0q2m4t7v1c8b6n5")).ports.length).toBeGreaterThan(0);
  });
  it("lists CI jobs and usage", async () => {
    expect(Array.isArray((await c.ci.listJobs()).data)).toBe(true);
    await c.ci.usage();
  });
  it("lists VMs", async () => {
    expect(Array.isArray((await c.vms.list()).data)).toBe(true);
  });
  it("reads the account balance", async () => {
    const a = await c.billing.account();
    expect(a.available).toBeDefined();
  });
});
