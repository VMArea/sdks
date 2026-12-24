// Type helpers over the generated OpenAPI types: pull request and response shapes out of operations by id.
import type { components, operations } from "./generated/schema.js";

export type Schemas = components["schemas"];

type Content<T> = T extends { content: { "application/json": infer R } } ? R : never;

/** JSON response body of an operation for a status code (default 200). */
export type Response<Op extends keyof operations, S extends number = 200> = operations[Op] extends { responses: infer R }
  ? S extends keyof R
    ? Content<R[S]>
    : never
  : never;

/** JSON request body of an operation. */
export type Body<Op extends keyof operations> = operations[Op] extends { requestBody: { content: { "application/json": infer B } } }
  ? B
  : operations[Op] extends { requestBody?: { content: { "application/json": infer B } } }
    ? B
    : never;

/** Query parameters of an operation, all optional here; required ones are explicit arguments of the method. */
export type QueryOf<Op extends keyof operations> = operations[Op] extends { parameters: { query?: infer Q } } ? NonNullable<Q> : never;

export type Sandbox = Schemas["Sandbox"];
export type SandboxWithToken = Schemas["SandboxWithToken"];
export type Vm = Schemas["Vm"];
export type VmActionAccepted = Schemas["VmActionAccepted"];
export type CiJob = Schemas["CiJob"];
export type BillingAccount = Schemas["BillingAccount"];
export type SandboxTemplate = Schemas["SandboxTemplate"];
export type Money = Schemas["MoneyMinor"];
/**
 * Consent to start a paid service at once: the person ordering agrees that the service starts now and that they pay for the days used
 * if they cancel within 14 days. `wordingVersion` names the text the person agreed to.
 */
export interface StartNow {
  wordingVersion: string;
}
