#!/usr/bin/env bash
# Copies the public part of the pinned OpenAPI spec (public-spec.mjs drops staff operations) and error catalogue into spec/ and records a checksum; `--check` fails on drift.
set -euo pipefail
cd "$(dirname "$0")/.."

SRC="${SPEC_SOURCE:-../control-plane/openapi}"
FILES=(vmarea-api.yaml ERRORS.md)

sums() { (cd "$1" && sha256sum "${FILES[@]}"); }

# collect DIR: the source files as they are published.
collect() {
  node scripts/public-spec.mjs "$SRC/vmarea-api.yaml" "$1/vmarea-api.yaml"
  cp "$SRC/ERRORS.md" "$1/ERRORS.md"
}

if [[ "${1:-}" == "--check" ]]; then
  # Drift between the pinned copy and its recorded checksum, and (when the source is reachable) the source.
  (cd spec && sha256sum -c SHA256SUMS >/dev/null) || { echo "spec/ differs from SHA256SUMS" >&2; exit 1; }
  if [[ -d "$SRC" ]]; then
    fresh="$(mktemp -d)"
    trap 'rm -rf "$fresh"' EXIT
    collect "$fresh"
    [[ "$(sums "$fresh")" == "$(sums spec)" ]] || { echo "spec drift: run scripts/sync-spec.sh" >&2; exit 1; }
  else
    echo "source $SRC not found; checked pinned checksums only"
  fi
  # Generated TypeScript types must match the pinned spec.
  ! grep -qE '^  /(admin|internal)/|x-internal' spec/vmarea-api.yaml || { echo "spec/ contains staff operations" >&2; exit 1; }
  tmp="$(mktemp)"
  pnpm --filter @vmarea/sdk exec openapi-typescript ../../spec/vmarea-api.yaml -o "$tmp" >/dev/null
  cmp -s "$tmp" packages/typescript/src/generated/schema.ts || { rm -f "$tmp"; echo "generated types are stale: run scripts/sync-spec.sh" >&2; exit 1; }
  rm -f "$tmp"
  echo "spec in sync"
  exit 0
fi

collect spec
(cd spec && sha256sum "${FILES[@]}" > SHA256SUMS)
pnpm --filter @vmarea/sdk generate
echo "synced from $SRC"
