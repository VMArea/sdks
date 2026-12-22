// Shared base for resource groups: holds the HTTP core and hides secrets from logs.
import type { HttpCore } from "../core.js";

export abstract class Resource {
  constructor(protected readonly core: HttpCore) {}
}

/** Makes a secret field non-enumerable, so console.log and JSON.stringify of the object do not print it. */
export function hideSecret<T extends object>(obj: T, field: string): T {
  const desc = Object.getOwnPropertyDescriptor(obj, field);
  if (desc && "value" in desc) Object.defineProperty(obj, field, { ...desc, enumerable: false });
  return obj;
}

export const enc = encodeURIComponent;
