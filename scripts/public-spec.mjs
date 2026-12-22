// Writes the public part of the OpenAPI spec: staff and internal operations, and every tag and component only they use, are left out.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(new URL("../packages/typescript/package.json", import.meta.url));
const { parseDocument, isMap } = require("yaml");
const [, , from, to] = process.argv;
const PRIVATE = /^\/(admin|internal)(\/|$)/;

const doc = parseDocument(readFileSync(from, "utf8"));
const paths = doc.get("paths");
for (const { key, value } of [...paths.items]) {
  for (const op of [...value.items]) if (isMap(op.value) && op.value.get("x-internal")) value.delete(op.key);
  const empty = !value.items.some((op) => /^(get|put|post|patch|delete|head|options)$/.test(String(op.key)));
  if (PRIVATE.test(String(key)) || value.get("x-internal") || empty) paths.delete(key);
}

const refs = (node, out) => {
  const seen = JSON.stringify(node?.toJSON?.() ?? null);
  for (const m of seen.matchAll(/"#\/components\/([^/"]+)\/([^/"]+)/g)) out.add(`${m[1]}/${m[2]}`);
  return out;
};
const components = doc.get("components");
const used = refs(paths, new Set());
for (let size = -1; size !== used.size; ) {
  size = used.size;
  for (const id of [...used]) refs(components.getIn(id.split("/")), used);
}
for (const group of components.items) {
  if (String(group.key) === "securitySchemes" || !isMap(group.value)) continue;
  for (const name of group.value.items.map((i) => String(i.key))) if (!used.has(`${group.key}/${name}`)) group.value.delete(name);
}

const spec = doc.toJSON();
const operations = Object.values(spec.paths).flatMap((p) => Object.values(p)).filter((o) => o && typeof o === "object" && !Array.isArray(o));
const schemes = new Set([...(spec.security ?? []), ...operations.flatMap((o) => o.security ?? [])].flatMap((s) => Object.keys(s)));
const secured = components.get("securitySchemes");
for (const name of secured.items.map((i) => String(i.key))) if (!schemes.has(name)) secured.delete(name);
const tags = new Set(operations.flatMap((o) => o.tags ?? []));
const list = doc.get("tags");
if (list) list.items = list.items.filter((t) => tags.has(t.get("name")));

const text = doc.toString({ lineWidth: 0 });
const leak = text.match(/.*(\/admin\/|\/internal\/).*/g);
if (leak) {
  console.error(`public-spec: staff paths are left in the text:\n${leak.join("\n")}`);
  process.exit(1);
}
writeFileSync(to, text);
