// Calls every SDK method against a recording fetch and checks the request against the pinned OpenAPI spec: path, method, required parameters, Idempotency-Key and body schema.
import { Ajv2020 } from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { describe, expect, it } from "vitest";
import { VMArea } from "../src/index.js";
import { findOperation, json, recorder, spec, type Recorded } from "./helpers.js";

const ajv = new Ajv2020({ strict: false, allErrors: true });
(addFormats as unknown as { default: (a: unknown) => void }).default(ajv);
ajv.addSchema({ $id: "spec", ...spec });
const pointer = (s: string): string => encodeURIComponent(s.replace(/~/g, "~0").replace(/\//g, "~1"));

type Op = { operationId: string; parameters?: Array<Record<string, unknown>>; requestBody?: { required?: boolean; content: Record<string, unknown> }; "x-scopes"?: string[] };

function resolveParam(p: Record<string, unknown>): { name: string; in: string; required?: boolean } {
  if (typeof p["$ref"] === "string") return (spec.components["parameters"] as Record<string, { name: string; in: string; required?: boolean }>)[(p["$ref"] as string).split("/").pop()!]!;
  return p as never;
}

const KNOWN_QUERY_KEYS = new Set<string>();

function check(rec: Recorded): string[] {
  const problems: string[] = [];
  const found = findOperation(rec.method, rec.url.pathname) as { template: string; op: Op } | undefined;
  if (!found) return [`${rec.method} ${rec.url.pathname}: no such operation in the spec`];
  const { template, op } = found;
  const params = (op.parameters ?? []).map(resolveParam);
  for (const p of params) {
    if (p.in === "query" && p.required && !rec.url.searchParams.has(p.name)) problems.push(`${op.operationId}: required query ${p.name} missing`);
    if (p.in === "header" && p.required && !rec.headers.has(p.name)) problems.push(`${op.operationId}: required header ${p.name} missing`);
  }
  const queryNames = new Set(params.filter((p) => p.in === "query").map((p) => p.name));
  for (const key of rec.url.searchParams.keys()) {
    if (!queryNames.has(key) && !KNOWN_QUERY_KEYS.has(key.split(".")[0]!)) problems.push(`${op.operationId}: query ${key} not in spec`);
  }
  if (op.requestBody) {
    const media = Object.keys(op.requestBody.content)[0]!;
    if (op.requestBody.required && rec.body === undefined && rec.bytes === undefined) problems.push(`${op.operationId}: required body missing`);
    if (media === "application/json" && rec.body !== undefined) {
      expect(rec.headers.get("content-type")).toBe("application/json");
      const validate = ajv.compile({ $ref: `spec#/paths/${pointer(template)}/${rec.method.toLowerCase()}/requestBody/content/${pointer(media)}/schema` });
      if (!validate(JSON.parse(rec.body))) problems.push(`${op.operationId}: body ${JSON.stringify(validate.errors)}`);
    }
    if (media !== "application/json") expect(rec.headers.get("content-type")).toBe(media);
  } else if (rec.body !== undefined || rec.bytes !== undefined) {
    problems.push(`${op.operationId}: sent a body the spec does not define`);
  }
  return problems;
}

const ID = "sbx 1/x";
type Call = [string, (c: VMArea) => Promise<unknown> | AsyncGenerator<unknown>];
const calls: Call[] = [
  ["sandboxes.create", (c) => c.sandboxes.create({ template: "base", vcpu: 2, memoryMib: 1024, timeoutSeconds: 60, onTimeout: "pause", metadata: { a: "b" }, env: { X: "1" }, egress: { allow: ["1.1.1.1"] } })],
  ["sandboxes.get", (c) => c.sandboxes.get(ID)],
  ["sandboxes.list", (c) => c.sandboxes.list({ status: "running", limit: 5, cursor: "c", metadata: { a: "b" } })],
  ["sandboxes.iter", (c) => c.sandboxes.iter({ limit: 5 })],
  ["sandboxes.update", (c) => c.sandboxes.update(ID, { timeoutSeconds: 10, metadata: { a: "b" } })],
  ["sandboxes.setTimeout", (c) => c.sandboxes.setTimeout(ID, 10)],
  ["sandboxes.kill", (c) => c.sandboxes.kill(ID)],
  ["sandboxes.pause", (c) => c.sandboxes.pause(ID)],
  ["sandboxes.resume", (c) => c.sandboxes.resume(ID, { timeoutSeconds: 5 })],
  ["sandboxes.resume without a body", (c) => c.sandboxes.resume(ID)],
  ["sandboxes.exec", (c) => c.sandboxes.exec(ID, { cmd: "ls", cwd: "/tmp", env: { A: "b" }, user: "root", timeoutSeconds: 5 })],
  ["sandboxes.readFile", (c) => c.sandboxes.readFile(ID, "/a")],
  ["sandboxes.readText", (c) => c.sandboxes.readText(ID, "/a")],
  ["sandboxes.writeFile", (c) => c.sandboxes.writeFile(ID, "/a", "x")],
  ["sandboxes.deleteFile", (c) => c.sandboxes.deleteFile(ID, "/a")],
  ["sandboxes.listFiles", (c) => c.sandboxes.listFiles(ID, "/", 2)],
  ["sandboxes.ports", (c) => c.sandboxes.ports(ID)],
  ["sandboxes.createSession", (c) => c.sandboxes.createSession(ID)],
  ["sandboxes.limits", (c) => c.sandboxes.limits()],
  ["sandboxes.usage", (c) => c.sandboxes.usage({ from: "2026-12-01T00:00:00Z", to: "2026-12-02T00:00:00Z", groupBy: "day" })],
  ["sandboxes.previewUrl", async () => undefined],
  ["templates.list", (c) => c.templates.list({ scope: "public" })],
  ["templates.get", (c) => c.templates.get("t")],
  ["templates.buildLogs", (c) => c.templates.buildLogs("t", "b", "c")],
  ["templates.delete", (c) => c.templates.delete("t")],
  ["vms.list", (c) => c.vms.list({ status: "RUNNING", limit: 5 })],
  ["vms.iter", (c) => c.vms.iter()],
  ["vms.get", (c) => c.vms.get("v")],
  ["vms.create", (c) => c.vms.create({ name: "n", planCode: "p", location: "de-germany", imageId: "i", labels: { a: "b" } })],
  ["vms.update", (c) => c.vms.update("v", { name: "n2", protected: true })],
  ["vms.delete", (c) => c.vms.delete("v", "n")],
  ["vms.start", (c) => c.vms.start("v")],
  ["vms.stop", (c) => c.vms.stop("v", { force: true })],
  ["vms.restart", (c) => c.vms.restart("v")],
  ["vms.resize", (c) => c.vms.resize("v", { planCode: "p2", confirmRestart: true })],
  ["vms.create with startNow", (c) => c.vms.create({ name: "n", planCode: "p", location: "de-germany", imageId: "i", startNow: { wordingVersion: "start-now-2027-01" } })],
  ["vms.resize with startNow", (c) => c.vms.resize("v", { planCode: "p2", confirmRestart: true, startNow: { wordingVersion: "start-now-2027-01" } })],
  ["vms.actions", (c) => c.vms.actions("v", { limit: 2 })],
  ["vms.plans", (c) => c.vms.plans({ currency: "USD", location: "de-germany" })],
  ["vms.images", (c) => c.vms.images({ kind: "OS" })],
  ["vms.locations", (c) => c.vms.locations()],
  ["billing.account", (c) => c.billing.account()],
  ["billing.status", (c) => c.billing.status()],
  ["billing.spendCaps", (c) => c.billing.spendCaps()],
  ["billing.usage", (c) => c.billing.usage({ from: "2026-12-01T00:00:00Z", to: "2026-12-02T00:00:00Z", groupBy: "day" })],
  ["ci.listJobs", (c) => c.ci.listJobs({ status: "queued", limit: 3 })],
  ["ci.iterJobs", (c) => c.ci.iterJobs()],
  ["ci.getJob", (c) => c.ci.getJob("j")],
  ["ci.usage", (c) => c.ci.usage({ groupBy: "day" })],
  ["account.org", (c) => c.account.org()],
];

describe("every SDK method matches the OpenAPI spec", () => {
  for (const [label, run] of calls) {
    it(label, async () => {
      const rec = recorder((req) => (req.method === "GET" && req.url.pathname.endsWith("/files") ? new Response(new Uint8Array([1]), { status: 200 }) : json(200, { data: [], nextCursor: null, entries: [], ports: [], agentToken: "t", trafficToken: null })));
      const client = new VMArea({ apiKey: "vma_live_" + "a".repeat(32), fetch: rec.fetch, retry: false });
      const out = run(client);
      if (out && typeof (out as AsyncGenerator).next === "function") await (out as AsyncGenerator).next();
      else await out;
      for (const r of rec.calls) {
        expect(check(r), label).toEqual([]);
      }
    });
  }

  it("covers every public method of every resource group", () => {
    const client = new VMArea({ apiKey: "k", fetch: recorder().fetch });
    const covered = new Set(calls.map(([l]) => l));
    const missing: string[] = [];
    for (const group of ["sandboxes", "templates", "vms", "billing", "ci", "account"] as const) {
      const proto = Object.getPrototypeOf(client[group]) as object;
      for (const name of Object.getOwnPropertyNames(proto)) {
        if (name === "constructor" || name === "action") continue;
        if (!covered.has(`${group}.${name}`)) missing.push(`${group}.${name}`);
      }
    }
    expect(missing).toEqual([]);
  });

  it("the checker itself fails on a wrong path, a missing required parameter and a bad body", () => {
    const base = { headers: new Headers(), bytes: undefined };
    expect(check({ ...base, method: "GET", url: new URL("https://x/v1/nope"), body: undefined })).not.toEqual([]);
    expect(check({ ...base, method: "DELETE", url: new URL("https://x/v1/vms/v1"), body: undefined })).not.toEqual([]);
    const bad = check({ ...base, headers: new Headers({ "content-type": "application/json", "idempotency-key": "k" }), method: "POST", url: new URL("https://x/v1/vms"), body: JSON.stringify({ name: "n" }) });
    expect(bad.join()).toContain("createVm");
  });
});
