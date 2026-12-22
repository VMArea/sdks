// Sandboxes: lifecycle, exec, files, ports, limits and usage, plus build-in templates.
import type { MutatingOptions, RequestOptions } from "../core.js";
import { type Page, paginate } from "../pagination.js";
import type { Body, QueryOf, Response, Sandbox, SandboxTemplate, SandboxWithToken, Schemas } from "../types.js";
import { Resource, enc, hideSecret } from "./base.js";

export type CreateSandboxParams = Body<"createSandbox">;
export type UpdateSandboxParams = Body<"updateSandbox">;
export type ExecParams = Body<"execInSandbox">;
export type ExecResult = Response<"execInSandbox">;
export type FileEntry = Response<"listSandboxFiles">["entries"][number];
export type ListSandboxesQuery = Omit<QueryOf<"listSandboxes">, "metadata"> & { metadata?: Record<string, string> };

/** Longest exec the API allows; the client waits this much plus a margin so a slow command is not cut off by the SDK. */
const EXEC_DEFAULT_SECONDS = 60;
const FILE_TIMEOUT_MS = 600_000;

export class Sandboxes extends Resource {
  /** Creates a sandbox. A generated Idempotency-Key makes retries after a network error safe. */
  async create(params: CreateSandboxParams = {}, options?: MutatingOptions): Promise<SandboxWithToken> {
    const sb = await this.core.send<SandboxWithToken>({ method: "POST", path: "/sandboxes", json: params, idempotency: "auto", response: "json", options });
    return hideSecret(sb, "agentToken");
  }

  get(id: string, options?: RequestOptions): Promise<Sandbox> {
    return this.core.send({ method: "GET", path: `/sandboxes/${enc(id)}`, response: "json", options });
  }

  list(query: ListSandboxesQuery = {}, options?: RequestOptions): Promise<Schemas["SandboxPage"]> {
    return this.core.send({ method: "GET", path: "/sandboxes", query: query as never, response: "json", options });
  }

  /** Iterates every sandbox across pages. */
  iter(query: Omit<ListSandboxesQuery, "cursor"> = {}, options?: RequestOptions): AsyncGenerator<Sandbox, void, undefined> {
    return paginate<Sandbox>((cursor) => this.list({ ...query, ...(cursor ? { cursor } : {}) }, options) as Promise<Page<Sandbox>>);
  }

  update(id: string, params: UpdateSandboxParams, options?: MutatingOptions): Promise<Sandbox> {
    return this.core.send({ method: "PATCH", path: `/sandboxes/${enc(id)}`, json: params, idempotency: "auto", response: "json", options });
  }

  /** Sets a running sandbox's remaining lifetime, counted from now. */
  setTimeout(id: string, timeoutSeconds: number, options?: MutatingOptions): Promise<Sandbox> {
    return this.update(id, { timeoutSeconds }, options);
  }

  /** Kills the sandbox and deletes its state. This cannot be undone. */
  async kill(id: string, options?: MutatingOptions): Promise<void> {
    await this.core.send({ method: "DELETE", path: `/sandboxes/${enc(id)}`, idempotency: "auto", response: "none", options });
  }

  /** Pauses the sandbox. The API answers 202 with the sandbox, `pausing` until the snapshot is taken, then `paused`. */
  pause(id: string, options?: MutatingOptions): Promise<Sandbox> {
    return this.core.send({ method: "POST", path: `/sandboxes/${enc(id)}/pause`, idempotency: "auto", response: "json", options });
  }

  /** Resumes a paused sandbox. Without `timeoutSeconds` it keeps its previous lifetime; no body is sent. */
  async resume(id: string, params: { timeoutSeconds?: number } = {}, options?: MutatingOptions): Promise<SandboxWithToken> {
    const json = params.timeoutSeconds === undefined ? undefined : { timeoutSeconds: params.timeoutSeconds };
    const sb = await this.core.send<SandboxWithToken>({ method: "POST", path: `/sandboxes/${enc(id)}/resume`, ...(json ? { json } : {}), idempotency: "auto", response: "json", options });
    return hideSecret(sb, "agentToken");
  }

  /** Runs a command. Not repeated after a network error or a 5xx unless you pass an idempotencyKey, because the command may already have run. */
  exec(id: string, params: ExecParams, options?: MutatingOptions): Promise<ExecResult> {
    const seconds = params.timeoutSeconds ?? EXEC_DEFAULT_SECONDS;
    return this.core.send({
      method: "POST",
      path: `/sandboxes/${enc(id)}/exec`,
      json: params,
      idempotency: "manual",
      response: "json",
      defaultTimeoutMs: seconds * 1000 + 15_000,
      options,
    });
  }

  readFile(id: string, path: string, options?: RequestOptions): Promise<Uint8Array> {
    return this.core.send({ method: "GET", path: `/sandboxes/${enc(id)}/files`, query: { path }, response: "bytes", defaultTimeoutMs: FILE_TIMEOUT_MS, options });
  }

  async readText(id: string, path: string, options?: RequestOptions): Promise<string> {
    return new TextDecoder().decode(await this.readFile(id, path, options));
  }

  /** Writes a file, creating parent folders. Up to 100 MiB. Pass an idempotencyKey to make retries safe. */
  async writeFile(id: string, path: string, content: string | Uint8Array | Blob, options?: MutatingOptions): Promise<void> {
    await this.core.send({
      method: "PUT",
      path: `/sandboxes/${enc(id)}/files`,
      query: { path },
      body: content,
      idempotency: "manual",
      response: "none",
      defaultTimeoutMs: FILE_TIMEOUT_MS,
      options,
    });
  }

  async deleteFile(id: string, path: string, options?: MutatingOptions): Promise<void> {
    await this.core.send({ method: "DELETE", path: `/sandboxes/${enc(id)}/files`, query: { path }, idempotency: "manual", response: "none", options });
  }

  listFiles(id: string, path: string, depth?: number, options?: RequestOptions): Promise<FileEntry[]> {
    return this.core
      .send<Response<"listSandboxFiles">>({ method: "GET", path: `/sandboxes/${enc(id)}/files/list`, query: { path, depth }, response: "json", options })
      .then((r) => r.entries);
  }

  async ports(id: string, options?: RequestOptions): Promise<Response<"listSandboxPorts">["ports"]> {
    return (await this.core.send<Response<"listSandboxPorts">>({ method: "GET", path: `/sandboxes/${enc(id)}/ports`, response: "json", options })).ports;
  }

  /** Credentials for talking to the sandbox's guest agent directly. The token is a secret. */
  async createSession(id: string, options?: MutatingOptions): Promise<Response<"createSandboxSession">> {
    const s = await this.core.send<Response<"createSandboxSession">>({ method: "POST", path: `/sandboxes/${enc(id)}/sessions`, idempotency: "manual", response: "json", options });
    return hideSecret(hideSecret(s, "agentToken"), "trafficToken");
  }

  limits(options?: RequestOptions): Promise<Response<"getSandboxLimits">> {
    return this.core.send({ method: "GET", path: "/sandboxes/limits", response: "json", options });
  }

  usage(query: { from: string; to: string; groupBy?: "day" | "sandbox" | "template" }, options?: RequestOptions): Promise<Response<"getSandboxUsage">> {
    return this.core.send({ method: "GET", path: "/sandboxes/usage", query, response: "json", options });
  }

  /** Public URL of a port, built from the sandbox's `previewUrlTemplate`. */
  previewUrl(sandbox: Pick<Sandbox, "previewUrlTemplate">, port: number): string {
    return sandbox.previewUrlTemplate.replace("{port}", String(port));
  }
}

export class Templates extends Resource {
  list(query: { scope?: "public" | "org" } = {}, options?: RequestOptions): Promise<SandboxTemplate[]> {
    return this.core.send({ method: "GET", path: "/sandbox-templates", query, response: "json", options });
  }

  get(id: string, options?: RequestOptions): Promise<Response<"getSandboxTemplate">> {
    return this.core.send({ method: "GET", path: `/sandbox-templates/${enc(id)}`, response: "json", options });
  }

  buildLogs(templateId: string, buildId: string, cursor?: string, options?: RequestOptions): Promise<Response<"getTemplateBuildLogs">> {
    return this.core.send({ method: "GET", path: `/sandbox-templates/${enc(templateId)}/builds/${enc(buildId)}/logs`, query: { cursor }, response: "json", options });
  }

  /** Deletes a custom template. Fails with `template_in_use` while sandboxes use it. */
  async delete(id: string, options?: MutatingOptions): Promise<void> {
    await this.core.send({ method: "DELETE", path: `/sandbox-templates/${enc(id)}`, idempotency: "auto", response: "none", options });
  }
}
