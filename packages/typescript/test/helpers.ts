// Test helpers: a recording fetch, response builders and a loader for the pinned OpenAPI spec.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { parse } from "yaml";

export interface Recorded {
  method: string;
  url: URL;
  headers: Headers;
  body: string | undefined;
  bytes: Uint8Array | undefined;
}

export type Responder = (req: Recorded, n: number) => Response | Promise<Response> | Error;

/** A fetch that records every request and answers with `respond`; an Error return rejects like a network failure. */
export function recorder(respond: Responder = () => json(200, {})) {
  const calls: Recorded[] = [];
  const fetchImpl: typeof fetch = async (input, init) => {
    const headers = new Headers(init?.headers);
    const raw = init?.body;
    const rec: Recorded = {
      method: init?.method ?? "GET",
      url: new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url),
      headers,
      body: typeof raw === "string" ? raw : undefined,
      bytes: raw instanceof Uint8Array ? raw : undefined,
    };
    calls.push(rec);
    const out = await respond(rec, calls.length);
    if (out instanceof Error) throw out;
    return out;
  };
  return { calls, fetch: fetchImpl };
}

export const json = (status: number, body: unknown, headers: Record<string, string> = {}): Response =>
  new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

export const apiError = (status: number, code: string, message = "msg", headers: Record<string, string> = {}, details?: unknown): Response =>
  json(status, { error: { code, message, ...(details ? { details } : {}), requestId: "req_test" } }, headers);

export const specPath = fileURLToPath(new URL("../../../spec/vmarea-api.yaml", import.meta.url));
export const spec = parse(readFileSync(specPath, "utf8")) as {
  paths: Record<string, Record<string, Record<string, unknown>>>;
  components: Record<string, Record<string, unknown>>;
};

import { Ajv2020 } from "ajv/dist/2020.js";
import addFormats from "ajv-formats";

const ajv = new Ajv2020({ strict: false, allErrors: true });
(addFormats as unknown as { default: (a: unknown) => void }).default(ajv);
ajv.addSchema({ $id: "spec", ...spec });
const pointer = (s: string): string => encodeURIComponent(s.replace(/~/g, "~0").replace(/\//g, "~1"));

/** Finds the spec path template and operation for a request path such as /v1/sandboxes/abc. */
export function findOperation(method: string, pathname: string): { template: string; op: Record<string, unknown> } | undefined {
  for (const [template, item] of Object.entries(spec.paths)) {
    const re = new RegExp(`^(/v1)?${template.replace(/\{[^}]+\}/g, "[^/]+")}$`);
    if (re.test(pathname) && item[method.toLowerCase()]) return { template, op: item[method.toLowerCase()]! };
  }
  return undefined;
}

export function validateBody(template: string, method: string, part: "requestBody" | `responses/${string}`, body: unknown): string[] {
  const p = part === "requestBody" ? "requestBody" : part;
  const validate = ajv.compile({ $ref: `spec#/paths/${pointer(template)}/${method.toLowerCase()}/${p}/content/${pointer("application/json")}/schema` });
  validate(body);
  return (validate.errors ?? []).map((e) => `${e.instancePath} ${e.message ?? ""}`.trim());
}

/** A fetch wrapper that checks every JSON 2xx response against the spec and collects the problems. */
export function validating(base: typeof fetch, problems: string[]): typeof fetch {
  return async (input, init) => {
    const res = await base(input, init);
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
    const method = init?.method ?? "GET";
    if (res.ok && res.status !== 204 && (res.headers.get("content-type") ?? "").includes("json")) {
      const found = findOperation(method, url.pathname);
      const body: unknown = await res.clone().json();
      if (!found) problems.push(`${method} ${url.pathname}: not in spec`);
      else {
        const responses = found.op["responses"] as Record<string, { content?: unknown }>;
        if (!responses[String(res.status)]?.content) problems.push(`${method} ${found.template}: status ${res.status} not documented`);
        else for (const e of validateBody(found.template, method, `responses/${res.status}`, body)) problems.push(`${method} ${found.template} ${res.status}: ${e}`);
      }
    }
    return res;
  };
}
