"""Request builders for every API call the client makes, written once and used by the sync and async clients."""
from __future__ import annotations

from typing import Any, Mapping, Optional, Union
from urllib.parse import quote

from ._core import Call
from .params import StartNow

JSON = Mapping[str, Any]
EXEC_DEFAULT_SECONDS = 60
FILE_TIMEOUT = 600.0


def _q(value: str) -> str:
    return quote(value, safe="")


def _body(**fields: Any) -> dict[str, Any]:
    return {k: v for k, v in fields.items() if v is not None}


def _opts(idempotency_key: Optional[str], timeout: Optional[float]) -> dict[str, Any]:
    return {"idempotency_key": idempotency_key, "timeout": timeout}


# Sandboxes

def sandbox_create(*, template: Optional[str], vcpu: Optional[int], memory_mib: Optional[int], timeout_seconds: Optional[int],
                   on_timeout: Optional[str], auto_resume: Optional[bool], env: Optional[JSON], metadata: Optional[JSON],
                   internet_access: Optional[bool], egress: Optional[JSON], public_previews: Optional[bool],
                   idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    body = _body(template=template, vcpu=vcpu, memoryMib=memory_mib, timeoutSeconds=timeout_seconds, onTimeout=on_timeout,
                 autoResume=auto_resume, env=env, metadata=metadata, internetAccess=internet_access, egress=egress,
                 publicPreviews=public_previews)
    return Call("POST", "/sandboxes", json=body, idempotency="auto", **_opts(idempotency_key, timeout))


def sandbox_get(sandbox_id: str, timeout: Optional[float]) -> Call:
    return Call("GET", f"/sandboxes/{_q(sandbox_id)}", timeout=timeout)


def sandbox_list(*, status: Optional[str], metadata: Optional[Mapping[str, str]], limit: Optional[int], cursor: Optional[str],
                 timeout: Optional[float]) -> Call:
    return Call("GET", "/sandboxes", params={"status": status, "metadata": dict(metadata) if metadata else None, "limit": limit,
                                              "cursor": cursor}, timeout=timeout)


def sandbox_update(sandbox_id: str, *, timeout_seconds: Optional[int], metadata: Optional[JSON], egress: Optional[JSON],
                   on_timeout: Optional[str], auto_resume: Optional[bool], idempotency_key: Optional[str],
                   timeout: Optional[float]) -> Call:
    body = _body(timeoutSeconds=timeout_seconds, metadata=metadata, egress=egress, onTimeout=on_timeout, autoResume=auto_resume)
    return Call("PATCH", f"/sandboxes/{_q(sandbox_id)}", json=body, idempotency="auto", **_opts(idempotency_key, timeout))


def sandbox_kill(sandbox_id: str, idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("DELETE", f"/sandboxes/{_q(sandbox_id)}", idempotency="auto", response="none", **_opts(idempotency_key, timeout))


def sandbox_pause(sandbox_id: str, idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("POST", f"/sandboxes/{_q(sandbox_id)}/pause", idempotency="auto", **_opts(idempotency_key, timeout))


def sandbox_resume(sandbox_id: str, timeout_seconds: Optional[int], idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("POST", f"/sandboxes/{_q(sandbox_id)}/resume", json=_body(timeoutSeconds=timeout_seconds) or None, idempotency="auto",
                **_opts(idempotency_key, timeout))


def sandbox_exec(sandbox_id: str, cmd: str, *, cwd: Optional[str], env: Optional[JSON], user: Optional[str],
                 timeout_seconds: Optional[int], idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    body = _body(cmd=cmd, cwd=cwd, env=env, user=user, timeoutSeconds=timeout_seconds)
    return Call("POST", f"/sandboxes/{_q(sandbox_id)}/exec", json=body, idempotency="manual",
                default_timeout=(timeout_seconds or EXEC_DEFAULT_SECONDS) + 15.0, **_opts(idempotency_key, timeout))


def file_read(sandbox_id: str, path: str, timeout: Optional[float]) -> Call:
    return Call("GET", f"/sandboxes/{_q(sandbox_id)}/files", params={"path": path}, response="bytes", default_timeout=FILE_TIMEOUT,
                timeout=timeout)


def file_write(sandbox_id: str, path: str, content: Union[bytes, str], idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    data = content.encode() if isinstance(content, str) else bytes(content)
    return Call("PUT", f"/sandboxes/{_q(sandbox_id)}/files", params={"path": path}, content=data, idempotency="manual", response="none",
                default_timeout=FILE_TIMEOUT, **_opts(idempotency_key, timeout))


def file_delete(sandbox_id: str, path: str, idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("DELETE", f"/sandboxes/{_q(sandbox_id)}/files", params={"path": path}, idempotency="manual", response="none",
                **_opts(idempotency_key, timeout))


def file_list(sandbox_id: str, path: str, depth: Optional[int], timeout: Optional[float]) -> Call:
    return Call("GET", f"/sandboxes/{_q(sandbox_id)}/files/list", params={"path": path, "depth": depth}, timeout=timeout)


def sandbox_ports(sandbox_id: str, timeout: Optional[float]) -> Call:
    return Call("GET", f"/sandboxes/{_q(sandbox_id)}/ports", timeout=timeout)


def sandbox_session(sandbox_id: str, idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("POST", f"/sandboxes/{_q(sandbox_id)}/sessions", idempotency="manual", **_opts(idempotency_key, timeout))


def sandbox_limits(timeout: Optional[float]) -> Call:
    return Call("GET", "/sandboxes/limits", timeout=timeout)


def sandbox_usage(*, from_: str, to: str, group_by: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", "/sandboxes/usage", params={"from": from_, "to": to, "groupBy": group_by}, timeout=timeout)


def preview_url(sandbox: Mapping[str, Any], port: int) -> str:
    return str(sandbox["previewUrlTemplate"]).replace("{port}", str(port))


# Templates

def template_list(scope: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", "/sandbox-templates", params={"scope": scope}, timeout=timeout)


def template_get(template_id: str, timeout: Optional[float]) -> Call:
    return Call("GET", f"/sandbox-templates/{_q(template_id)}", timeout=timeout)


def template_build_logs(template_id: str, build_id: str, cursor: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", f"/sandbox-templates/{_q(template_id)}/builds/{_q(build_id)}/logs", params={"cursor": cursor}, timeout=timeout)


def template_delete(template_id: str, idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("DELETE", f"/sandbox-templates/{_q(template_id)}", idempotency="auto", response="none", **_opts(idempotency_key, timeout))


# Cloud VMs

def vm_list(*, status: Optional[str], location: Optional[str], label: Optional[str], limit: Optional[int], cursor: Optional[str],
            timeout: Optional[float]) -> Call:
    return Call("GET", "/vms", params={"status": status, "location": location, "label": label, "limit": limit, "cursor": cursor},
                timeout=timeout)


def vm_get(vm_id: str, timeout: Optional[float]) -> Call:
    return Call("GET", f"/vms/{_q(vm_id)}", timeout=timeout)


def vm_create(*, name: str, plan_code: str, location: str, image_id: str, hostname: Optional[str], ssh_key_ids: Optional[list[str]],
              password: Optional[str], startup_script_id: Optional[str], startup_script: Optional[str], firewall_ids: Optional[list[str]],
              private_network_id: Optional[str], backup_add_on: Optional[bool], labels: Optional[JSON], accept_windows_byol: Optional[bool],
              start_now: Optional[StartNow], idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    body = _body(name=name, planCode=plan_code, location=location, imageId=image_id, hostname=hostname, sshKeyIds=ssh_key_ids,
                 password=password, startupScriptId=startup_script_id, startupScript=startup_script, firewallIds=firewall_ids,
                 privateNetworkId=private_network_id, backupAddOn=backup_add_on, labels=labels, acceptWindowsByol=accept_windows_byol, startNow=dict(start_now) if start_now is not None else None)
    return Call("POST", "/vms", json=body, idempotency="auto", **_opts(idempotency_key, timeout))


def vm_update(vm_id: str, *, name: Optional[str], labels: Optional[JSON], protected: Optional[bool], idempotency_key: Optional[str],
              timeout: Optional[float]) -> Call:
    return Call("PATCH", f"/vms/{_q(vm_id)}", json=_body(name=name, labels=labels, protected=protected), idempotency="auto",
                **_opts(idempotency_key, timeout))


def vm_delete(vm_id: str, confirm_name: str, idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("DELETE", f"/vms/{_q(vm_id)}", params={"confirmName": confirm_name}, idempotency="auto", **_opts(idempotency_key, timeout))


def vm_action(vm_id: str, action: str, body: Optional[dict[str, Any]], idempotency_key: Optional[str], timeout: Optional[float]) -> Call:
    return Call("POST", f"/vms/{_q(vm_id)}/actions/{action}", json=body, idempotency="auto", **_opts(idempotency_key, timeout))


def vm_actions(vm_id: str, limit: Optional[int], cursor: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", f"/vms/{_q(vm_id)}/actions", params={"limit": limit, "cursor": cursor}, timeout=timeout)


def vm_plans(currency: Optional[str], location: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", "/vms/plans", params={"currency": currency, "location": location}, timeout=timeout)


def vm_images(kind: Optional[str], os_family: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", "/images", params={"kind": kind, "osFamily": os_family}, timeout=timeout)


def vm_locations(timeout: Optional[float]) -> Call:
    return Call("GET", "/locations", timeout=timeout)


# Billing, CI and account

def billing_account(timeout: Optional[float]) -> Call:
    return Call("GET", "/billing/account", timeout=timeout)


def billing_spend_caps(timeout: Optional[float]) -> Call:
    return Call("GET", "/billing/spend-caps", timeout=timeout)


def billing_status(timeout: Optional[float]) -> Call:
    return Call("GET", "/billing/status", timeout=timeout)


def billing_usage(*, from_: Optional[str], to: Optional[str], group_by: Optional[str], product_scope: Optional[str],
                  timeout: Optional[float]) -> Call:
    return Call("GET", "/billing/usage", params={"from": from_, "to": to, "groupBy": group_by, "productScope": product_scope},
                timeout=timeout)


def ci_list_jobs(*, status: Optional[str], repository: Optional[str], size: Optional[str], from_: Optional[str], to: Optional[str],
                 limit: Optional[int], cursor: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", "/ci/jobs", params={"status": status, "repository": repository, "size": size, "from": from_, "to": to,
                                            "limit": limit, "cursor": cursor}, timeout=timeout)


def ci_get_job(job_id: str, timeout: Optional[float]) -> Call:
    return Call("GET", f"/ci/jobs/{_q(job_id)}", timeout=timeout)


def ci_usage(*, from_: Optional[str], to: Optional[str], group_by: Optional[str], timeout: Optional[float]) -> Call:
    return Call("GET", "/ci/usage", params={"from": from_, "to": to, "groupBy": group_by}, timeout=timeout)


def account_org(timeout: Optional[float]) -> Call:
    return Call("GET", "/org", timeout=timeout)
