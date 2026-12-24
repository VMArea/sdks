"""Generates src/vmarea/types.py (TypedDicts) from the pinned OpenAPI spec; `--check` fails when the file is stale."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "spec" / "vmarea-api.yaml"
OUT = ROOT / "python" / "src" / "vmarea" / "types.py"

# Component schemas the client exposes; everything they reference is generated too.
ROOTS = [
    "Sandbox", "SandboxWithToken", "SandboxPage", "SandboxTemplate", "Vm", "VmActionAccepted", "VmAction", "VmActionPage", "VmPage", "VmPlan",
    "Image", "Location", "BillingAccount", "Subscription", "SubscriptionCancellation", "Payment", "IpAddress", "UsageSummary", "CiJob", "CiJobPage", "Organization", "MoneyMinor", "MoneyDecimal",
]
# Responses whose schema is written inline in the spec: (method, path, status) -> type name.
INLINE = {
    ("post", "/sandboxes/{sandboxId}/exec", "200"): "ExecResult",
    ("get", "/sandboxes/{sandboxId}/files/list", "200"): "FileList",
    ("get", "/sandboxes/{sandboxId}/ports", "200"): "PortList",
    ("post", "/sandboxes/{sandboxId}/sessions", "200"): "SandboxSession",
    ("get", "/sandboxes/limits", "200"): "SandboxLimits",
    ("get", "/sandboxes/usage", "200"): "SandboxUsage",
    ("get", "/billing/status", "200"): "BillingStatus",
    ("get", "/billing/spend-caps", "200"): "SpendCapList",
    ("get", "/ci/usage", "200"): "CiUsage",
    ("get", "/sandbox-templates/{templateId}", "200"): "SandboxTemplateDetail",
    ("get", "/sandbox-templates/{templateId}/builds/{buildId}/logs", "200"): "BuildLogs",
}

HEADER = '''"""Response types generated from the OpenAPI spec by scripts/gen_types.py. Do not edit by hand; `--check` in CI fails on drift."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict, Union
'''


class Gen:
    def __init__(self, spec: dict) -> None:
        self.spec = spec
        self.defs: dict[str, str] = {}
        self.order: list[str] = []
        self.pending: list[str] = []

    def ref_name(self, ref: str) -> str:
        name = ref.rsplit("/", 1)[-1]
        if name not in self.defs and name not in self.pending:
            self.pending.append(name)
        return name

    def type_of(self, s: dict, hint: str) -> str:
        if "$ref" in s:
            return self.ref_name(s["$ref"])
        if "allOf" in s or "oneOf" in s or "anyOf" in s:
            if "oneOf" in s or "anyOf" in s:
                parts = [self.type_of(p, hint) for p in s.get("oneOf", s.get("anyOf"))]
                return "Union[" + ", ".join(dict.fromkeys(parts)) + "]"
            self.define(hint, s)
            return hint
        t = s.get("type")
        nullable = False
        if isinstance(t, list):
            nullable = "null" in t
            t = next((x for x in t if x != "null"), None)
        if "enum" in s:
            vals = [v for v in s["enum"] if v is not None]
            base = "Literal[" + ", ".join(repr(v) for v in vals) + "]" if vals else "Any"
            nullable = nullable or None in s["enum"]
        elif t == "string":
            base = "str"
        elif t == "integer":
            base = "int"
        elif t == "number":
            base = "float"
        elif t == "boolean":
            base = "bool"
        elif t == "array":
            base = f"List[{self.type_of(s.get('items', {}), hint + 'Item')}]"
        elif t == "object" or "properties" in s or "additionalProperties" in s:
            if "properties" in s:
                self.define(hint, s)
                base = hint
            else:
                ap = s.get("additionalProperties")
                base = f"Dict[str, {self.type_of(ap, hint + 'Value') if isinstance(ap, dict) and ap else 'Any'}]"
        else:
            base = "Any"
        return f"Optional[{base}]" if nullable else base

    def define(self, name: str, s: dict) -> None:
        if name in self.defs:
            return
        self.defs[name] = ""
        bases: list[str] = []
        props: dict = {}
        required: list[str] = []
        parts = s.get("allOf") or [s]
        for p in parts:
            if "$ref" in p:
                bases.append(self.ref_name(p["$ref"]))
            else:
                props.update(p.get("properties", {}))
                required += p.get("required", [])
        req_lines, opt_lines = [], []
        for k, v in props.items():
            ann = self.type_of(v, name + k[:1].upper() + k[1:])
            (req_lines if k in required else opt_lines).append((k, ann))
        base_list = ", ".join(bases) if bases else "TypedDict"
        out = []

        import keyword

        def block(cls: str, parents: str, lines: list, total: bool) -> str:
            if any(keyword.iskeyword(k) for k, _ in lines):
                fields = ", ".join(f"{k!r}: {a}" for k, a in lines)
                tail = "" if total else ", total=False"
                return f"{cls} = TypedDict({cls!r}, {{{fields}}}{tail})"
            head = f"class {cls}({parents}{'' if total else ', total=False'}):"
            body = [f"    {self.key(k)}: {a}" for k, a in lines] or ["    pass"]
            return "\n".join([head, *body])

        functional = any(keyword.iskeyword(k) for k, _ in req_lines + opt_lines)
        if functional and not bases:
            if opt_lines and req_lines:
                out.append(block(f"_{name}Required", base_list, req_lines, True))
                out.append(block(f"_{name}Optional", base_list, opt_lines, False))
                out.append(f"class {name}(_{name}Required, _{name}Optional):\n    pass")
            else:
                out.append(block(name, base_list, req_lines or opt_lines, bool(req_lines)))
        elif opt_lines and (req_lines or bases):
            out.append(block(f"_{name}Required", base_list, req_lines, True))
            out.append(block(name, f"_{name}Required", opt_lines, False))
        elif opt_lines:
            out.append(block(name, base_list, opt_lines, False))
        else:
            out.append(block(name, base_list, req_lines, True))
        self.defs[name] = "\n\n\n".join(out)
        self.order.append(name)

    @staticmethod
    def key(k: str) -> str:
        if not k.isidentifier():
            raise SystemExit(f"property name {k!r} is not a Python identifier; extend the generator")
        return k

    def run(self) -> str:
        schemas = self.spec["components"]["schemas"]
        for name in ROOTS:
            self.pending.append(name)
        for (method, path, status), name in INLINE.items():
            schema = self.spec["paths"][path][method]["responses"][status]["content"]["application/json"]["schema"]
            if "$ref" in schema:
                self.pending.append(name)
                self.defs[name] = f"{name} = {self.type_of(schema, name)}"
                self.order.append(name)
                continue
            self.define(name, schema)
        while self.pending:
            name = self.pending.pop(0)
            if name in self.defs:
                continue
            s = schemas[name]
            if s.get("type") == "object" or "allOf" in s:
                self.define(name, s)
            else:
                self.defs[name] = f"{name} = {self.type_of(s, name)}"
                self.order.append(name)
        # Bases must precede subclasses: emit in dependency order.
        emitted: list[str] = []

        def emit(n: str) -> None:
            if n in emitted:
                return
            text = self.defs[n]
            for other in self.defs:
                if other != n and other in self._deps(text) and other not in emitted:
                    emit(other)
            emitted.append(n)

        for n in sorted(self.defs):
            emit(n)
        return HEADER + "\n\n" + "\n\n\n".join(self.defs[n] for n in emitted if self.defs[n]) + "\n"

    @staticmethod
    def _deps(text: str) -> set[str]:
        import re

        return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))


def main() -> int:
    text = Gen(yaml.safe_load(SPEC.read_text())).run()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            print("python/src/vmarea/types.py is stale: run python/scripts/gen_types.py", file=sys.stderr)
            return 1
        print("python types in sync")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
