// Starts a Prism mock of the pinned spec on port 4010 for contract tests, and stops it afterwards.
import { type ChildProcess, spawn } from "node:child_process";

let proc: ChildProcess | undefined;
const PORT = 4010;

export async function setup() {
  proc = spawn("./node_modules/.bin/prism", ["mock", "-p", String(PORT), "../../spec/vmarea-api.yaml"], { stdio: "ignore" });
  for (let i = 0; i < 120; i++) {
    try {
      await fetch(`http://127.0.0.1:${PORT}/`);
      return;
    } catch {
      await new Promise((r) => setTimeout(r, 500));
    }
  }
  throw new Error("Prism mock did not start");
}

export async function teardown() {
  proc?.kill();
}
