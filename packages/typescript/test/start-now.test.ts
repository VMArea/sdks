// Consent to start at once: sent only when the caller passes it, and `consent_required` is a typed error with the wording version.
import { describe, expect, it } from "vitest";
import { ConsentRequiredError, ValidationError, VMArea } from "../src/index.js";
import { apiError, json, recorder, type Responder } from "./helpers.js";

const client = (respond?: Responder) => {
  const rec = recorder(respond ?? (() => json(202, {})));
  return { rec, vmarea: new VMArea({ apiKey: "k", fetch: rec.fetch }) };
};
const order = { name: "n", planCode: "p", location: "de-germany", imageId: "i" };
const startNow = { wordingVersion: "start-now-2027-01" };

describe("startNow", () => {
  it("is never added by the SDK", async () => {
    const { rec, vmarea } = client();
    await vmarea.vms.create(order);
    await vmarea.vms.resize("v", { planCode: "p2", confirmRestart: true });
    for (const call of rec.calls) expect(JSON.parse(call.body!)).not.toHaveProperty("startNow");
  });

  it("is sent as passed", async () => {
    const { rec, vmarea } = client();
    await vmarea.vms.create({ ...order, startNow });
    await vmarea.vms.resize("v", { planCode: "p2", confirmRestart: true, startNow });
    expect(rec.calls.map((c) => (JSON.parse(c.body!) as { startNow: unknown }).startNow)).toEqual([startNow, startNow]);
  });

  it("throws ConsentRequiredError with reason and wording version, without retrying", async () => {
    const { rec, vmarea } = client(() => apiError(422, "consent_required", "Consent is needed.", {}, { reason: "start_now", ...startNow }));
    const err = await vmarea.vms.create(order).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ConsentRequiredError);
    expect(err).toBeInstanceOf(ValidationError);
    expect(err).toMatchObject({ status: 422, code: "consent_required", reason: "start_now", wordingVersion: startNow.wordingVersion });
    expect(rec.calls).toHaveLength(1);
  });

  it("has no wording version for another consent", async () => {
    const { vmarea } = client(() => apiError(422, "consent_required"));
    const err = (await vmarea.vms.create(order).catch((e: unknown) => e)) as ConsentRequiredError;
    expect(err).toBeInstanceOf(ConsentRequiredError);
    expect(err.reason).toBeUndefined();
    expect(err.wordingVersion).toBeUndefined();
  });
});
