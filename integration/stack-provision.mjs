// Creates three organizations on a running browser stack (one with a card and balance, two with neither: one per test language), each with an API key, and writes the connection details as JSON to the file given.
import { writeFileSync } from "node:fs";

const [, , outFile, apiPort, outsidePort] = process.argv;
const outside = `http://localhost:${outsidePort}`;
const api = `http://localhost:${apiPort}`;

async function control(path, body) {
  const res = await fetch(`${outside}/control/${path}`, { method: "POST", body: JSON.stringify(body) });
  if (!res.ok) throw new Error(`control ${path}: ${await res.text()}`);
  return res.json();
}

async function provision({ scopes = ["sandboxes:read", "sandboxes:write", "templates:write", "vms:read", "vms:write", "vms:power", "billing:read", "ci:read", "ci:write"], balanceMinor = "100000", card = true } = {}) {
  const org = await control("org", { members: ["OWNER"], card, ...(balanceMinor === "0" ? {} : { balanceMinor }), currency: "USD" });
  const session = await control("session", { userId: org.users[0].id, orgId: org.orgId, stepUp: true });
  const res = await fetch(`${api}/v1/org/api-keys`, {
    method: "POST",
    headers: { "content-type": "application/json", cookie: `vma_session=${session.token}; vma_csrf=${session.csrf}`, "x-csrf-token": session.csrf },
    body: JSON.stringify({ name: "sdk-check", scopes }),
  });
  if (res.status !== 201) throw new Error(`api key: ${res.status} ${await res.text()}`);
  const key = await res.json();
  return { orgId: org.orgId, apiKey: key.secret };
}

const funded = await provision();
const bare = [await provision({ card: false, balanceMinor: "0" }), await provision({ card: false, balanceMinor: "0" })];
writeFileSync(outFile, JSON.stringify({ apiUrl: `${api}/v1`, controlUrl: `${outside}/control`, ...funded, bare }, null, 2));
