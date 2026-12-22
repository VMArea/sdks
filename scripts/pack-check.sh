#!/usr/bin/env bash
# Packs @vmarea/sdk and installs the tarball into clean ESM, CJS and TypeScript projects, then imports and type-checks it.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$root/packages/typescript"
pnpm build >/dev/null
tgz="$(npm pack --ignore-scripts --pack-destination "$tmp" --silent | tail -1)"
tar -tzf "$tmp/$tgz" | sed 's|^package/||' | sort > "$tmp/files.txt"
for f in dist/index.js dist/index.cjs dist/index.d.ts dist/index.d.cts package.json README.md LICENSE; do
  grep -qx "$f" "$tmp/files.txt" || { echo "tarball is missing $f" >&2; exit 1; }
done
if grep -E '^(src|test|node_modules)/|\.env' "$tmp/files.txt"; then echo "tarball contains files that must not ship" >&2; exit 1; fi

mkdir "$tmp/esm" "$tmp/cjs" "$tmp/ts"
cd "$tmp/esm" && npm init -y >/dev/null && npm pkg set type=module >/dev/null && npm i --silent "$tmp/$tgz"
cat > t.mjs <<'JS'
import { VMArea, APIError, NotFoundError } from "@vmarea/sdk";
const c = new VMArea({ apiKey: "vma_live_x", fetch: async () => new Response(JSON.stringify({ error: { code: "not_found", message: "m", requestId: "r" } }), { status: 404 }) });
const e = await c.sandboxes.get("x").catch((x) => x);
if (!(e instanceof NotFoundError) || !(e instanceof APIError)) throw new Error("ESM import broken");
console.log("esm ok");
JS
node t.mjs
cd "$tmp/cjs" && npm init -y >/dev/null && npm i --silent "$tmp/$tgz"
cat > t.cjs <<'JS'
const { VMArea, NotFoundError } = require("@vmarea/sdk");
const c = new VMArea({ apiKey: "vma_live_x", fetch: async () => new Response(JSON.stringify({ error: { code: "not_found", message: "m" } }), { status: 404 }) });
c.sandboxes.get("x").catch((e) => { if (!(e instanceof NotFoundError)) throw new Error("CJS require broken"); console.log("cjs ok"); });
JS
node t.cjs
cd "$tmp/ts" && npm init -y >/dev/null && npm pkg set type=module >/dev/null && npm i --silent "$tmp/$tgz" typescript@5 @types/node@22
cat > t.ts <<'TS'
import { VMArea, type Sandbox } from "@vmarea/sdk";
const c = new VMArea({ apiKey: "k" });
const run = async (): Promise<Sandbox> => c.sandboxes.create({ template: "base", timeoutSeconds: 60 });
// @ts-expect-error vcpu must be a number
void c.sandboxes.create({ vcpu: "two" });
void run;
TS
for res in node16 bundler; do
  npx tsc --noEmit --strict --skipLibCheck --target es2022 --module "$([ $res = node16 ] && echo node16 || echo esnext)" --moduleResolution "$res" t.ts
done
echo "package ok"
