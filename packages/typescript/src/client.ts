// VMArea client: typed wrapper over the generated OpenAPI types with sandboxes, CI, servers and billing helpers.
import createClient from "openapi-fetch";
import type { components, operations, paths } from "./generated/schema.js";
import { type ErrorBody, errorFromResponse } from "./errors.js";
import { newIdempotencyKey } from "./idempotency.js";
import { type Page, paginate } from "./pagination.js";
import { type RetryOptions, withRetry } from "./retry.js";

export type Schemas = components["schemas"];
type Json<Op extends keyof operations> = operations[Op] extends { responses: { 200: { content: { "application/json": infer R } } } } ? R : never;
type Query<Op extends keyof operations> = operations[Op] extends { parameters: { query?: infer Q } } ? NonNullable<Q> : never;
type Body<Op extends keyof operations> = operations[Op] extends { requestBody?: { content: { "application/json": infer B } } } ? B : never;

export type Sandbox = Schemas["Sandbox"];
export type Vm = Schemas["Vm"];
export type CiJob = Schemas["CiJob"];
export type CreateSandboxParams = Body<"createSandbox">;
export type CreateVmParams = Body<"createVm">;
export type ExecParams = Body<"execInSandbox">;
export type ExecResult = Json<"execInSandbox">;
export type BillingAccount = Schemas["BillingAccount"];

export interface ClientOptions {
  /** API key (`vma_live_...`). Falls back to the VMAREA_API_KEY environment variable. */
  apiKey?: string;
  /** Defaults to https://api.vmarea.com/v1, or VMAREA_API_URL. */
  baseUrl?: string;
  /** Retry policy for 429 and 503. Pass `false` to disable. */
  retry?: RetryOptions | false;
  fetch?: typeof fetch;
}

export interface RequestOptions {
  /** Sent as Idempotency-Key. Generated for you when the API requires one. */
  idempotencyKey?: string;
  signal?: AbortSignal;
}

type Result = { data?: unknown; error?: unknown; response: Response };

export class VMArea {
  readonly raw: ReturnType<typeof createClient<paths>>;
  readonly sandboxes: Sandboxes;
  readonly ci: Ci;
  readonly vms: Vms;
  readonly billing: Billing;

  constructor(options: ClientOptions = {}) {
    const env = typeof process !== "undefined" ? process.env : {};
    const apiKey = options.apiKey ?? env["VMAREA_API_KEY"];
    if (!apiKey) throw new Error("VMArea API key missing: pass apiKey or set VMAREA_API_KEY");
    const base = options.fetch ?? globalThis.fetch.bind(globalThis);
    this.raw = createClient<paths>({
      baseUrl: (options.baseUrl ?? env["VMAREA_API_URL"] ?? "https://api.vmarea.com/v1").replace(/\/$/, ""),
      headers: { Authorization: `Bearer ${apiKey}`, "User-Agent": "vmarea-sdk-typescript/0.1.0" },
      fetch: options.retry === false ? base : withRetry(base, options.retry),
    });
    this.sandboxes = new Sandboxes(this);
    this.ci = new Ci(this);
    this.vms = new Vms(this);
    this.billing = new Billing(this);
  }

  /** @internal Throw a typed error for a failed result, otherwise return its data. */
  async unwrap<T>(p: Promise<Result>): Promise<T> {
    const r = await p;
    if (r.error !== undefined || !r.response.ok) {
      throw errorFromResponse(r.response.status, r.error as ErrorBody | undefined, r.response.headers);
    }
    return r.data as T;
  }
}

const idem = (o: RequestOptions | undefined, required = false) => {
  const key = o?.idempotencyKey ?? (required ? newIdempotencyKey() : undefined);
  return key ? { "Idempotency-Key": key } : {};
};

class Sandboxes {
  constructor(private c: VMArea) {}

  create(params: CreateSandboxParams = {}, o?: RequestOptions) {
    return this.c.unwrap<Schemas["SandboxWithToken"]>(
      this.c.raw.POST("/sandboxes", { body: params, params: { header: idem(o, true) } as never, signal: o?.signal }),
    );
  }
  get(id: string) {
    return this.c.unwrap<Sandbox>(this.c.raw.GET("/sandboxes/{sandboxId}", { params: { path: { sandboxId: id } } }));
  }
  list(query: Query<"listSandboxes"> = {}) {
    return this.c.unwrap<Schemas["SandboxPage"]>(this.c.raw.GET("/sandboxes", { params: { query } }));
  }
  /** Iterate every sandbox across pages. */
  iter(query: Omit<Query<"listSandboxes">, "cursor"> = {}) {
    return paginate<Sandbox>((cursor) => this.list({ ...query, cursor }) as Promise<Page<Sandbox>>);
  }
  kill(id: string, o?: RequestOptions) {
    return this.c.unwrap<void>(this.c.raw.DELETE("/sandboxes/{sandboxId}", { params: { path: { sandboxId: id }, header: idem(o) as never } }));
  }
  pause(id: string, o?: RequestOptions) {
    return this.c.unwrap<Sandbox>(this.c.raw.POST("/sandboxes/{sandboxId}/pause", { params: { path: { sandboxId: id }, header: idem(o) as never } }));
  }
  resume(id: string, o?: RequestOptions) {
    return this.c.unwrap<Sandbox>(this.c.raw.POST("/sandboxes/{sandboxId}/resume", { params: { path: { sandboxId: id }, header: idem(o) as never }, body: {} }));
  }
  exec(id: string, params: ExecParams, o?: RequestOptions) {
    return this.c.unwrap<ExecResult>(
      this.c.raw.POST("/sandboxes/{sandboxId}/exec", { params: { path: { sandboxId: id }, header: idem(o) as never }, body: params, signal: o?.signal }),
    );
  }
  async readFile(id: string, path: string): Promise<Uint8Array> {
    const buf = await this.c.unwrap<ArrayBuffer>(
      this.c.raw.GET("/sandboxes/{sandboxId}/files", { params: { path: { sandboxId: id }, query: { path } }, parseAs: "arrayBuffer" }),
    );
    return new Uint8Array(buf);
  }
  async readText(id: string, path: string): Promise<string> {
    return new TextDecoder().decode(await this.readFile(id, path));
  }
  writeFile(id: string, path: string, content: string | Uint8Array, o?: RequestOptions) {
    return this.c.unwrap<void>(
      this.c.raw.PUT("/sandboxes/{sandboxId}/files", {
        params: { path: { sandboxId: id }, query: { path }, header: idem(o) as never },
        body: content as never,
        bodySerializer: (b: unknown) => b as BodyInit,
        headers: { "Content-Type": "application/octet-stream" },
      }),
    );
  }
  listFiles(id: string, path: string, depth?: number) {
    return this.c.unwrap<Json<"listSandboxFiles">>(
      this.c.raw.GET("/sandboxes/{sandboxId}/files/list", { params: { path: { sandboxId: id }, query: { path, depth } } }),
    );
  }
  ports(id: string) {
    return this.c.unwrap<Json<"listSandboxPorts">>(this.c.raw.GET("/sandboxes/{sandboxId}/ports", { params: { path: { sandboxId: id } } }));
  }
  limits() {
    return this.c.unwrap<Json<"getSandboxLimits">>(this.c.raw.GET("/sandboxes/limits"));
  }
  usage(query: Query<"getSandboxUsage"> = {}) {
    return this.c.unwrap<Json<"getSandboxUsage">>(this.c.raw.GET("/sandboxes/usage", { params: { query } }));
  }
  /** Preview URL for a port, built from the sandbox's `previewUrlTemplate`. */
  previewUrl(sandbox: Pick<Sandbox, "previewUrlTemplate">, port: number): string {
    return sandbox.previewUrlTemplate.replace("{port}", String(port));
  }
}

class Ci {
  constructor(private c: VMArea) {}
  listJobs(query: Query<"listCiJobs"> = {}) {
    return this.c.unwrap<Schemas["CiJobPage"]>(this.c.raw.GET("/ci/jobs", { params: { query } }));
  }
  iterJobs(query: Omit<Query<"listCiJobs">, "cursor"> = {}) {
    return paginate<CiJob>((cursor) => this.listJobs({ ...query, cursor }) as Promise<Page<CiJob>>);
  }
  getJob(id: string) {
    return this.c.unwrap<Json<"getCiJob">>(this.c.raw.GET("/ci/jobs/{jobId}", { params: { path: { jobId: id } } }));
  }
  usage(query: Query<"getCiUsage"> = {}) {
    return this.c.unwrap<Json<"getCiUsage">>(this.c.raw.GET("/ci/usage", { params: { query } }));
  }
}

class Vms {
  constructor(private c: VMArea) {}
  list(query: Query<"listVms"> = {}) {
    return this.c.unwrap<Schemas["VmPage"]>(this.c.raw.GET("/vms", { params: { query } }));
  }
  iter(query: Omit<Query<"listVms">, "cursor"> = {}) {
    return paginate<Vm>((cursor) => this.list({ ...query, cursor }) as Promise<Page<Vm>>);
  }
  get(id: string) {
    return this.c.unwrap<Json<"getVm">>(this.c.raw.GET("/vms/{vmId}", { params: { path: { vmId: id } } }));
  }
  /** Idempotency-Key is required by the API; one is generated when you do not pass it. */
  create(params: CreateVmParams, o?: RequestOptions) {
    return this.c.unwrap<Json<"createVm"> | Schemas["VmActionAccepted"]>(
      this.c.raw.POST("/vms", { body: params, params: { header: idem(o, true) } as never, signal: o?.signal }),
    );
  }
  start(id: string, o?: RequestOptions) {
    return this.c.unwrap<Schemas["VmActionAccepted"]>(this.c.raw.POST("/vms/{vmId}/actions/start", { params: { path: { vmId: id }, header: idem(o, true) as never } }));
  }
  stop(id: string, o?: RequestOptions) {
    return this.c.unwrap<Schemas["VmActionAccepted"]>(this.c.raw.POST("/vms/{vmId}/actions/stop", { params: { path: { vmId: id }, header: idem(o, true) as never }, body: {} }));
  }
  restart(id: string, o?: RequestOptions) {
    return this.c.unwrap<Schemas["VmActionAccepted"]>(this.c.raw.POST("/vms/{vmId}/actions/restart", { params: { path: { vmId: id }, header: idem(o, true) as never } }));
  }
  plans() {
    return this.c.unwrap<Json<"listVmPlans">>(this.c.raw.GET("/vms/plans"));
  }
}

class Billing {
  constructor(private c: VMArea) {}
  /** Balance and billing state (needs the billing:read scope). */
  account() {
    return this.c.unwrap<BillingAccount>(this.c.raw.GET("/billing/account"));
  }
  status() {
    return this.c.unwrap<Json<"getBillingStatus">>(this.c.raw.GET("/billing/status"));
  }
  usage(query: Query<"getUsageSummary"> = {}) {
    return this.c.unwrap<Json<"getUsageSummary">>(this.c.raw.GET("/billing/usage", { params: { query } }));
  }
}
