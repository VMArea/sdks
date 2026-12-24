// Cloud VMs: list, create, delete, power and resize actions, plus the public catalogue of plans, images and locations.
import type { MutatingOptions, RequestOptions } from "../core.js";
import { type Page, paginate } from "../pagination.js";
import type { Body, QueryOf, Response, Schemas, StartNow, Vm, VmActionAccepted } from "../types.js";
import { Resource, enc } from "./base.js";

export type CreateVmParams = Omit<Body<"createVm">, "startNow"> & {
  /**
   * Personal accounts only: pass it when the person ordering agrees that the service starts now and that they pay for the days used
   * if they cancel within 14 days. The SDK never sends it by itself. Without it the API answers `consent_required`.
   */
  startNow?: StartNow;
};

export type ResizeVmParams = Omit<Body<"resizeVm">, "startNow"> & {
  /**
   * Personal accounts only: pass it when the person ordering agrees that the service starts now and that they pay for the days used
   * if they cancel within 14 days. The SDK never sends it by itself. Needed for an upgrade while `Subscription.cancelUntil` is set.
   */
  startNow?: StartNow;
};
export type ListVmsQuery = QueryOf<"listVms">;

export class Vms extends Resource {
  list(query: ListVmsQuery = {}, options?: RequestOptions): Promise<Schemas["VmPage"]> {
    return this.core.send({ method: "GET", path: "/vms", query: query as never, response: "json", options });
  }

  iter(query: Omit<ListVmsQuery, "cursor"> = {}, options?: RequestOptions): AsyncGenerator<Vm, void, undefined> {
    return paginate<Vm>((cursor) => this.list({ ...query, ...(cursor ? { cursor } : {}) }, options) as Promise<Page<Vm>>);
  }

  get(id: string, options?: RequestOptions): Promise<Vm> {
    return this.core.send({ method: "GET", path: `/vms/${enc(id)}`, response: "json", options });
  }

  /** Orders a server and starts billing it (personal accounts: see `params.startNow`). The API requires an Idempotency-Key; one is generated when you pass none. */
  create(params: CreateVmParams, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.core.send({ method: "POST", path: "/vms", json: params, idempotency: "auto", response: "json", options });
  }

  update(id: string, params: Body<"updateVm">, options?: MutatingOptions): Promise<Vm> {
    return this.core.send({ method: "PATCH", path: `/vms/${enc(id)}`, json: params, idempotency: "auto", response: "json", options });
  }

  /** Deletes the server now. `confirmName` must equal the server's name. */
  delete(id: string, confirmName: string, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.core.send({ method: "DELETE", path: `/vms/${enc(id)}`, query: { confirmName }, idempotency: "auto", response: "json", options });
  }

  start(id: string, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.action(id, "start", undefined, options);
  }

  stop(id: string, params: { force?: boolean } = {}, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.action(id, "stop", params, options);
  }

  restart(id: string, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.action(id, "restart", undefined, options);
  }

  resize(id: string, params: ResizeVmParams, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.action(id, "resize", params, options);
  }

  actions(id: string, query: { limit?: number; cursor?: string } = {}, options?: RequestOptions): Promise<Schemas["VmActionPage"]> {
    return this.core.send({ method: "GET", path: `/vms/${enc(id)}/actions`, query, response: "json", options });
  }

  plans(query: { currency?: Schemas["Currency"]; location?: string } = {}, options?: RequestOptions): Promise<Response<"listVmPlans">> {
    return this.core.send({ method: "GET", path: "/vms/plans", query, response: "json", options });
  }

  images(query: { kind?: string; osFamily?: string } = {}, options?: RequestOptions): Promise<Response<"listImages">> {
    return this.core.send({ method: "GET", path: "/images", query, response: "json", options });
  }

  locations(options?: RequestOptions): Promise<Response<"listLocations">> {
    return this.core.send({ method: "GET", path: "/locations", response: "json", options });
  }

  private action(id: string, name: "start" | "stop" | "restart" | "resize", json: unknown, options?: MutatingOptions): Promise<VmActionAccepted> {
    return this.core.send({ method: "POST", path: `/vms/${enc(id)}/actions/${name}`, ...(json !== undefined ? { json } : {}), idempotency: "auto", response: "json", options });
  }
}
