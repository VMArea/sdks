#!/usr/bin/env bash
# Starts the control-plane browser stack (real API, database, queues and billing; stub sandbox engine, cards and nodes) on ports of its own,
# creates two organizations with API keys, runs a command with VMAREA_STACK_ENV set, then stops the stack.
# Ports default to 4810-4813; override with BROWSER_API_PORT and BROWSER_OUTSIDE_PORT (and the console and admin ports) if something else uses them.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cp="${CONTROL_PLANE_DIR:-$here/../../control-plane}"
[[ -d "$cp/tests/browser" ]] || { echo "control-plane not found at $cp (set CONTROL_PLANE_DIR)" >&2; exit 2; }
export BROWSER_API_PORT="${BROWSER_API_PORT:-4810}" BROWSER_CONSOLE_PORT="${BROWSER_CONSOLE_PORT:-4811}" BROWSER_ADMIN_PORT="${BROWSER_ADMIN_PORT:-4812}" BROWSER_OUTSIDE_PORT="${BROWSER_OUTSIDE_PORT:-4813}"
out="$(mktemp -d)"
log="$out/stack.log"
(cd "$cp" && exec setsid pnpm browser:stack) >"$log" 2>&1 &
pid=$!
stop() {
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for _ in $(seq 1 20); do kill -0 -- "-$pid" 2>/dev/null || break; sleep 1; done
  rm -rf "$out"
}
trap stop EXIT
for _ in $(seq 1 240); do
  grep -q "browser stack ready" "$log" && break
  kill -0 "$pid" 2>/dev/null || { tail -40 "$log" >&2; echo "browser stack exited early" >&2; exit 1; }
  sleep 1
done
grep -q "browser stack ready" "$log" || { tail -40 "$log" >&2; echo "browser stack did not start" >&2; exit 1; }
node "$here/stack-provision.mjs" "$out/env.json" "$BROWSER_API_PORT" "$BROWSER_OUTSIDE_PORT"
VMAREA_STACK_ENV="$out/env.json" "$@"
