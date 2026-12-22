// Runs every fenced "ts run" block of a README against the real API harness (VMAREA_TEST_ENV), so examples cannot rot.
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { resolve, join } from "node:path";

const [readme, pkgDir] = process.argv.slice(2);
const env = JSON.parse(readFileSync(process.env.VMAREA_TEST_ENV, "utf8"));
const src = readFileSync(readme, "utf8");
const blocks = [...src.matchAll(/```ts run\n([\s\S]*?)```/g)].map((m) => m[1]);
const dir = join(process.env.TMPDIR ?? "/tmp", `readme-check-${process.pid}`);
mkdirSync(dir, { recursive: true });
let failed = 0;
blocks.forEach((code, i) => {
  const file = join(dir, `block${i}.mjs`);
  writeFileSync(file, code.replace(/from "@vmarea\/sdk"/g, `from ${JSON.stringify(resolve(pkgDir, "dist/index.js"))}`));
  const r = spawnSync("node", [file], { encoding: "utf8", env: { ...process.env, VMAREA_API_KEY: env.apiKey, VMAREA_API_URL: env.apiUrl } });
  console.log(`block ${i}: ${r.status === 0 ? "ok" : "FAILED"}\n${r.stdout}${r.stderr}`);
  if (r.status !== 0) failed++;
});
console.log(`${blocks.length} blocks, ${failed} failed`);
process.exit(failed || !blocks.length ? 1 : 0);
