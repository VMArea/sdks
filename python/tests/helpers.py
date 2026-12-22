"""Test helpers: spec loading with $ref resolution, request matching and response validation."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

import httpx
import yaml
from jsonschema import Draft202012Validator

SPEC_PATH = Path(__file__).resolve().parents[2] / "spec" / "vmarea-api.yaml"
SPEC: dict[str, Any] = yaml.safe_load(SPEC_PATH.read_text())


def deref(node: Any, seen: tuple[str, ...] = ()) -> Any:
    """Inlines $ref pointers into a plain schema. A reference cycle is cut and left permissive."""
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in seen:
                return {}
            target: Any = SPEC
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            return deref(target, (*seen, ref))
        return {k: deref(v, seen) for k, v in node.items()}
    if isinstance(node, list):
        return [deref(v, seen) for v in node]
    return node


def find_operation(method: str, path: str) -> Optional[tuple[str, dict[str, Any]]]:
    for template, item in SPEC["paths"].items():
        pattern = "^(/v1)?" + re.sub(r"\{[^}]+\}", "[^/]+", template) + "$"
        if re.match(pattern, path) and method.lower() in item:
            return template, item[method.lower()]
    return None


def schema_errors(schema: Any, value: Any) -> list[str]:
    validator = Draft202012Validator(deref(schema), format_checker=Draft202012Validator.FORMAT_CHECKER)
    return [f"{'/'.join(map(str, e.path))}: {e.message}" for e in validator.iter_errors(value)]


def resolve_param(p: dict[str, Any]) -> dict[str, Any]:
    return SPEC["components"]["parameters"][p["$ref"].rsplit("/", 1)[-1]] if "$ref" in p else p


def err(status: int, code: str, message: str = "msg", **headers: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message, "requestId": "req_test"}}, headers=headers)
