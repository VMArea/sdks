// Idempotency-Key helper: a random key to pass with any POST, PUT, PATCH or DELETE.

export function newIdempotencyKey(): string {
  return globalThis.crypto.randomUUID();
}
