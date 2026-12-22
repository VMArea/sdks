#!/usr/bin/env bash
# Starts the real-API harness (control-plane code, throwaway Postgres and Redis, fake runtime), runs a command with VMAREA_TEST_ENV set, then stops it.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cp="${CONTROL_PLANE_DIR:-$here/../../control-plane}"
[[ -x "$cp/node_modules/.bin/tsx" ]] || { echo "control-plane not found at $cp (set CONTROL_PLANE_DIR)" >&2; exit 2; }
out="$(mktemp -d)"
log="$out/harness.log"
CONTROL_PLANE_DIR="$cp" "$cp/node_modules/.bin/tsx" "$here/harness/server.mjs" "$out/env.json" >"$log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; rm -rf "$out"' EXIT
for _ in $(seq 1 240); do
  [[ -s "$out/env.json" ]] && break
  kill -0 "$pid" 2>/dev/null || { cat "$log" >&2; echo "harness exited early" >&2; exit 1; }
  sleep 1
done
[[ -s "$out/env.json" ]] || { cat "$log" >&2; echo "harness did not start" >&2; exit 1; }
VMAREA_TEST_ENV="$out/env.json" "$@"
