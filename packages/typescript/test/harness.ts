// Starts the real-API harness for integration tests, or reuses one given through VMAREA_TEST_ENV.
import { type ChildProcess, spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export interface HarnessEnv {
  apiUrl: string;
  compatUrl: string;
  controlUrl: string;
  apiKey: string;
  orgId: string;
}

const here = fileURLToPath(new URL(".", import.meta.url));
const harnessDir = process.env["VMAREA_HARNESS_DIR"];

export function controlPlaneDir(): string | undefined {
  const dir = resolve(process.env["CONTROL_PLANE_DIR"] ?? resolve(here, "../../../../control-plane"));
  return harnessDir && existsSync(join(dir, "node_modules/.bin/tsx")) ? dir : undefined;
}

export const harnessAvailable = (): boolean => Boolean(process.env["VMAREA_TEST_ENV"]) || controlPlaneDir() !== undefined;

export async function startHarness(extraEnv: Record<string, string> = {}): Promise<{ env: HarnessEnv; stop: () => void }> {
  const given = process.env["VMAREA_TEST_ENV"];
  if (given && Object.keys(extraEnv).length === 0) return { env: JSON.parse(readFileSync(given, "utf8")) as HarnessEnv, stop: () => undefined };
  const cp = controlPlaneDir();
  if (!cp) throw new Error("no API to test against: set VMAREA_TEST_ENV");
  const dir = mkdtempSync(join(tmpdir(), "vmarea-it-"));
  const out = join(dir, "env.json");
  const proc: ChildProcess = spawn(join(cp, "node_modules/.bin/tsx"), [join(harnessDir!, "server.mjs"), out], {
    env: { ...process.env, CONTROL_PLANE_DIR: cp, ...extraEnv },
    stdio: ["ignore", "ignore", "pipe"],
  });
  let log = "";
  proc.stderr?.on("data", (d: Buffer) => (log += d.toString()));
  const stop = () => {
    proc.kill("SIGTERM");
    setTimeout(() => rmSync(dir, { recursive: true, force: true }), 3000).unref();
  };
  for (let i = 0; i < 240; i++) {
    if (existsSync(out) && readFileSync(out, "utf8").trim()) return { env: JSON.parse(readFileSync(out, "utf8")) as HarnessEnv, stop };
    if (proc.exitCode !== null) throw new Error(`harness exited early: ${log.slice(-2000)}`);
    await new Promise((r) => setTimeout(r, 1000));
  }
  stop();
  throw new Error(`harness did not start: ${log.slice(-2000)}`);
}

export async function control<T = unknown>(env: HarnessEnv, path: string, body: unknown = {}): Promise<T> {
  const res = await fetch(`${env.controlUrl}${path}`, { method: "POST", body: JSON.stringify(body) });
  if (!res.ok) throw new Error(`control ${path}: ${await res.text()}`);
  return (await res.json()) as T;
}

export async function newOrg(env: HarnessEnv, opts: { scopes?: string[]; fundMinor?: string; verified?: boolean } = {}): Promise<{ orgId: string; apiKey: string }> {
  return control(env, "/org", opts);
}
