// VMArea client: typed resource groups over a small fetch core, with generated OpenAPI types.
import { HttpCore, type ClientOptions } from "./core.js";
import { Account, Billing, Ci } from "./resources/account.js";
import { Sandboxes, Templates } from "./resources/sandboxes.js";
import { Vms } from "./resources/vms.js";

export class VMArea {
  readonly sandboxes: Sandboxes;
  readonly templates: Templates;
  readonly vms: Vms;
  readonly billing: Billing;
  readonly ci: Ci;
  readonly account: Account;

  constructor(options: ClientOptions = {}) {
    const core = new HttpCore(options);
    this.sandboxes = new Sandboxes(core);
    this.templates = new Templates(core);
    this.vms = new Vms(core);
    this.billing = new Billing(core);
    this.ci = new Ci(core);
    this.account = new Account(core);
  }

  /** Never prints the key: console.log(client) shows only the resource groups. */
  toJSON(): Record<string, string> {
    return { client: "VMArea" };
  }
}
