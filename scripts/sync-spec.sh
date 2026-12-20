#!/usr/bin/env bash
# Copies the pinned OpenAPI spec and error catalogue into spec/ and records a checksum; `--check` fails on drift.
set -euo pipefail
cd "$(dirname "$0")/.."

SRC="${SPEC_SOURCE:-../control-plane/openapi}"
FILES=(vmarea-api.yaml ERRORS.md)

sums() { (cd "$1" && sha256sum "${FILES[@]}"); }

if [[ "${1:-}" == "--check" ]]; then
  # Drift between the pinned copy and its recorded checksum, and (when the source is reachable) the source.
  (cd spec && sha256sum -c SHA256SUMS >/dev/null) || { echo "spec/ differs from SHA256SUMS" >&2; exit 1; }
  if [[ -d "$SRC" ]]; then
    [[ "$(sums "$SRC")" == "$(sums spec)" ]] || { echo "spec drift: run scripts/sync-spec.sh" >&2; exit 1; }
  else
    echo "source $SRC not found; checked pinned checksums only"
  fi
  # Generated TypeScript types must match the pinned spec.
  tmp="$(mktemp)"
  pnpm --filter @vmarea/sdk exec openapi-typescript ../../spec/vmarea-api.yaml -o "$tmp" >/dev/null
  cmp -s "$tmp" packages/typescript/src/generated/schema.ts || { rm -f "$tmp"; echo "generated types are stale: run scripts/sync-spec.sh" >&2; exit 1; }
  rm -f "$tmp"
  echo "spec in sync"
  exit 0
fi

for f in "${FILES[@]}"; do cp "$SRC/$f" "spec/$f"; done
(cd spec && sha256sum "${FILES[@]}" > SHA256SUMS)
pnpm --filter @vmarea/sdk generate
echo "synced from $SRC"
