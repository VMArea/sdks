"""Resource methods written once as request descriptions; the sync and async clients run them."""
from __future__ import annotations

from typing import Any, Optional

from ._core import camel

Req = dict[str, Any]


def _r(method: str, path: str, **kw: Any) -> Req:
    return {"method": method, "path": path, **kw}


def list_sandboxes(status: Optional[str] = None, limit: Optional[int] = None, cursor: Optional[str] = None) -> Req:
    return _r("GET", "/sandboxes", params={"status": status, "limit": limit, "cursor": cursor})


def create_sandbox(idempotency_key: Optional[str] = None, **kw: Any) -> Req:
    return _r("POST", "/sandboxes", json=camel(**kw), idempotency_key=idempotency_key, idempotent_required=True)


def get_sandbox(sid: str) -> Req:
    return _r("GET", f"/sandboxes/{sid}")


def kill_sandbox(sid: str, idempotency_key: Optional[str] = None) -> Req:
    return _r("DELETE", f"/sandboxes/{sid}", idempotency_key=idempotency_key)


def pause_sandbox(sid: str, idempotency_key: Optional[str] = None) -> Req:
    return _r("POST", f"/sandboxes/{sid}/pause", idempotency_key=idempotency_key)


def resume_sandbox(sid: str, idempotency_key: Optional[str] = None) -> Req:
    return _r("POST", f"/sandboxes/{sid}/resume", json={}, idempotency_key=idempotency_key)


def exec_sandbox(sid: str, cmd: str, idempotency_key: Optional[str] = None, **kw: Any) -> Req:
    return _r("POST", f"/sandboxes/{sid}/exec", json={"cmd": cmd, **camel(**kw)}, idempotency_key=idempotency_key)


def read_file(sid: str, path: str) -> Req:
    return _r("GET", f"/sandboxes/{sid}/files", params={"path": path}, raw=True)


def write_file(sid: str, path: str, content: "bytes | str", idempotency_key: Optional[str] = None) -> Req:
    data = content.encode() if isinstance(content, str) else content
    return _r("PUT", f"/sandboxes/{sid}/files", params={"path": path}, content=data, idempotency_key=idempotency_key)


def list_files(sid: str, path: str, depth: Optional[int] = None) -> Req:
    return _r("GET", f"/sandboxes/{sid}/files/list", params={"path": path, "depth": depth})


def sandbox_ports(sid: str) -> Req:
    return _r("GET", f"/sandboxes/{sid}/ports")


def list_ci_jobs(**kw: Any) -> Req:
    return _r("GET", "/ci/jobs", params=kw)


def ci_usage(**kw: Any) -> Req:
    return _r("GET", "/ci/usage", params=kw)


def list_vms(**kw: Any) -> Req:
    return _r("GET", "/vms", params=kw)


def get_vm(vid: str) -> Req:
    return _r("GET", f"/vms/{vid}")


def create_vm(idempotency_key: Optional[str] = None, **kw: Any) -> Req:
    return _r("POST", "/vms", json=camel(**kw), idempotency_key=idempotency_key, idempotent_required=True)


def vm_action(vid: str, action: str, idempotency_key: Optional[str] = None) -> Req:
    body: Optional[dict[str, Any]] = {} if action == "stop" else None
    return _r("POST", f"/vms/{vid}/actions/{action}", json=body, idempotency_key=idempotency_key,
              idempotent_required=True)


def billing_account() -> Req:
    return _r("GET", "/billing/account")


def billing_usage(**kw: Any) -> Req:
    return _r("GET", "/billing/usage", params=kw)


def preview_url(sandbox: dict[str, Any], port: int) -> str:
    return str(sandbox["previewUrlTemplate"]).replace("{port}", str(port))
