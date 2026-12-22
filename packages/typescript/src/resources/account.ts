// Account reads: balance and usage, CI jobs and usage, and the signed-in user and organization.
import type { RequestOptions } from "../core.js";
import { type Page, paginate } from "../pagination.js";
import type { BillingAccount, CiJob, QueryOf, Response, Schemas } from "../types.js";
import { Resource, enc } from "./base.js";

export class Billing extends Resource {
  /** Balance and billing state. Needs the billing:read scope. */
  account(options?: RequestOptions): Promise<BillingAccount> {
    return this.core.send({ method: "GET", path: "/billing/account", response: "json", options });
  }

  /** Balance-state banner. Works with any of the billing:read, sandboxes:read, vms:read or ci:read scopes. */
  status(options?: RequestOptions): Promise<Response<"getBillingStatus">> {
    return this.core.send({ method: "GET", path: "/billing/status", response: "json", options });
  }

  /** Spend caps for usage (sandboxes, CI), as `{ data: [...] }`. Needs the billing:read scope. */
  spendCaps(options?: RequestOptions): Promise<Response<"listSpendCaps">> {
    return this.core.send({ method: "GET", path: "/billing/spend-caps", response: "json", options });
  }

  usage(query: QueryOf<"getUsageSummary"> = {}, options?: RequestOptions): Promise<Schemas["UsageSummary"]> {
    return this.core.send({ method: "GET", path: "/billing/usage", query, response: "json", options });
  }
}

export class Ci extends Resource {
  listJobs(query: QueryOf<"listCiJobs"> = {}, options?: RequestOptions): Promise<Schemas["CiJobPage"]> {
    return this.core.send({ method: "GET", path: "/ci/jobs", query: query as never, response: "json", options });
  }

  iterJobs(query: Omit<QueryOf<"listCiJobs">, "cursor"> = {}, options?: RequestOptions): AsyncGenerator<CiJob, void, undefined> {
    return paginate<CiJob>((cursor) => this.listJobs({ ...query, ...(cursor ? { cursor } : {}) }, options) as Promise<Page<CiJob>>);
  }

  getJob(id: string, options?: RequestOptions): Promise<CiJob> {
    return this.core.send({ method: "GET", path: `/ci/jobs/${enc(id)}`, response: "json", options });
  }

  usage(query: QueryOf<"getCiUsage"> = {}, options?: RequestOptions): Promise<Response<"getCiUsage">> {
    return this.core.send({ method: "GET", path: "/ci/usage", query: query as never, response: "json", options });
  }
}

export class Account extends Resource {
  /** The organization the API key belongs to. */
  org(options?: RequestOptions): Promise<Response<"getOrg">> {
    return this.core.send({ method: "GET", path: "/org", response: "json", options });
  }
}
