"""Sync and async VMArea clients over httpx: typed methods, safe retries, timeouts, typed errors and pagination."""
from __future__ import annotations

import time
from typing import Any, Callable, Iterator, List, Mapping, Optional, Union

import httpx

from . import _calls as calls
from . import types as t
from ._core import Call, Config, SecretDict, backoff, parse, prepare, retryable, to_error
from .errors import APIConnectionError, APITimeoutError
from .params import StartNow

JSON = Mapping[str, Any]
Bytes = Union[bytes, str]


def _wrap_error(exc: httpx.HTTPError) -> Exception:
    if isinstance(exc, httpx.TimeoutException):
        return APITimeoutError("The request timed out.")
    return APIConnectionError("The request could not be completed: network error.")


def _hide(obj: Any, *fields: str) -> Any:
    return SecretDict(obj) if isinstance(obj, dict) and any(f in obj for f in fields) else obj


class _Base:
    def __init__(self, api_key: Optional[str], base_url: Optional[str], max_retries: int, retry_base_delay: float, retry_max_delay: float,
                 timeout: Optional[float], headers: Optional[Mapping[str, str]]) -> None:
        self._cfg = Config(api_key, base_url, max_retries, retry_base_delay, retry_max_delay, timeout, headers)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(base_url={self._cfg.base_url!r})"


# ---------------------------------------------------------------- sync

class _Group:
    def __init__(self, client: VMArea) -> None:
        self._c = client


class Sandboxes(_Group):
    def create(self, *, template: Optional[str] = None, vcpu: Optional[int] = None, memory_mib: Optional[int] = None,
               timeout_seconds: Optional[int] = None, on_timeout: Optional[str] = None, auto_resume: Optional[bool] = None,
               env: Optional[JSON] = None, metadata: Optional[JSON] = None, internet_access: Optional[bool] = None,
               egress: Optional[JSON] = None, public_previews: Optional[bool] = None, idempotency_key: Optional[str] = None,
               timeout: Optional[float] = None) -> t.SandboxWithToken:
        """Creates a sandbox. A generated Idempotency-Key makes retries after a network error safe."""
        return _hide(self._c._send(calls.sandbox_create(template=template, vcpu=vcpu, memory_mib=memory_mib, timeout_seconds=timeout_seconds,
                                                         on_timeout=on_timeout, auto_resume=auto_resume, env=env, metadata=metadata,
                                                         internet_access=internet_access, egress=egress, public_previews=public_previews,
                                                         idempotency_key=idempotency_key, timeout=timeout)), "agentToken")

    def get(self, sandbox_id: str, *, timeout: Optional[float] = None) -> t.Sandbox:
        return self._c._send(calls.sandbox_get(sandbox_id, timeout))

    def list(self, *, status: Optional[str] = None, metadata: Optional[Mapping[str, str]] = None, limit: Optional[int] = None,
             cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.SandboxPage:
        return self._c._send(calls.sandbox_list(status=status, metadata=metadata, limit=limit, cursor=cursor, timeout=timeout))

    def iter(self, *, status: Optional[str] = None, metadata: Optional[Mapping[str, str]] = None, limit: Optional[int] = None,
             timeout: Optional[float] = None) -> Iterator[t.Sandbox]:
        return self._c._iter(lambda cur: calls.sandbox_list(status=status, metadata=metadata, limit=limit, cursor=cur, timeout=timeout))

    def update(self, sandbox_id: str, *, timeout_seconds: Optional[int] = None, metadata: Optional[JSON] = None, egress: Optional[JSON] = None,
               on_timeout: Optional[str] = None, auto_resume: Optional[bool] = None, idempotency_key: Optional[str] = None,
               timeout: Optional[float] = None) -> t.Sandbox:
        return self._c._send(calls.sandbox_update(sandbox_id, timeout_seconds=timeout_seconds, metadata=metadata, egress=egress,
                                                   on_timeout=on_timeout, auto_resume=auto_resume, idempotency_key=idempotency_key,
                                                   timeout=timeout))

    def set_timeout(self, sandbox_id: str, timeout_seconds: int, **kw: Any) -> t.Sandbox:
        """Sets a running sandbox's remaining lifetime, counted from now."""
        return self.update(sandbox_id, timeout_seconds=timeout_seconds, **kw)

    def kill(self, sandbox_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> None:
        """Kills the sandbox and deletes its state. This cannot be undone."""
        self._c._send(calls.sandbox_kill(sandbox_id, idempotency_key, timeout))

    def pause(self, sandbox_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.Sandbox:
        return self._c._send(calls.sandbox_pause(sandbox_id, idempotency_key, timeout))

    def resume(self, sandbox_id: str, *, timeout_seconds: Optional[int] = None, idempotency_key: Optional[str] = None,
               timeout: Optional[float] = None) -> t.SandboxWithToken:
        return _hide(self._c._send(calls.sandbox_resume(sandbox_id, timeout_seconds, idempotency_key, timeout)), "agentToken")

    def exec(self, sandbox_id: str, cmd: str, *, cwd: Optional[str] = None, env: Optional[JSON] = None, user: Optional[str] = None,
             timeout_seconds: Optional[int] = None, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.ExecResult:
        """Runs a command. Not repeated after a network error or a 5xx unless you pass idempotency_key, because it may have run."""
        return self._c._send(calls.sandbox_exec(sandbox_id, cmd, cwd=cwd, env=env, user=user, timeout_seconds=timeout_seconds,
                                                 idempotency_key=idempotency_key, timeout=timeout))

    def read_file(self, sandbox_id: str, path: str, *, timeout: Optional[float] = None) -> bytes:
        return self._c._send(calls.file_read(sandbox_id, path, timeout))

    def read_text(self, sandbox_id: str, path: str, *, timeout: Optional[float] = None) -> str:
        return self.read_file(sandbox_id, path, timeout=timeout).decode()

    def write_file(self, sandbox_id: str, path: str, content: Bytes, *, idempotency_key: Optional[str] = None,
                   timeout: Optional[float] = None) -> None:
        """Writes a file, creating parent folders. Up to 100 MiB. Pass idempotency_key to make retries safe."""
        self._c._send(calls.file_write(sandbox_id, path, content, idempotency_key, timeout))

    def delete_file(self, sandbox_id: str, path: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> None:
        self._c._send(calls.file_delete(sandbox_id, path, idempotency_key, timeout))

    def list_files(self, sandbox_id: str, path: str, *, depth: Optional[int] = None, timeout: Optional[float] = None) -> List[Any]:
        out: t.FileList = self._c._send(calls.file_list(sandbox_id, path, depth, timeout))
        return out["entries"]

    def ports(self, sandbox_id: str, *, timeout: Optional[float] = None) -> List[Any]:
        out: t.PortList = self._c._send(calls.sandbox_ports(sandbox_id, timeout))
        return out["ports"]

    def create_session(self, sandbox_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.SandboxSession:
        """Credentials for talking to the sandbox's guest agent directly. The token is a secret."""
        return _hide(self._c._send(calls.sandbox_session(sandbox_id, idempotency_key, timeout)), "agentToken", "trafficToken")

    def limits(self, *, timeout: Optional[float] = None) -> t.SandboxLimits:
        return self._c._send(calls.sandbox_limits(timeout))

    def usage(self, *, from_: str, to: str, group_by: Optional[str] = None, timeout: Optional[float] = None) -> t.SandboxUsage:
        return self._c._send(calls.sandbox_usage(from_=from_, to=to, group_by=group_by, timeout=timeout))

    def preview_url(self, sandbox: Mapping[str, Any], port: int) -> str:
        """Public URL of a port, built from the sandbox's previewUrlTemplate."""
        return calls.preview_url(sandbox, port)


class Templates(_Group):
    def list(self, *, scope: Optional[str] = None, timeout: Optional[float] = None) -> List[t.SandboxTemplate]:
        return self._c._send(calls.template_list(scope, timeout))

    def get(self, template_id: str, *, timeout: Optional[float] = None) -> t.SandboxTemplateDetail:
        return self._c._send(calls.template_get(template_id, timeout))

    def build_logs(self, template_id: str, build_id: str, *, cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.BuildLogs:
        return self._c._send(calls.template_build_logs(template_id, build_id, cursor, timeout))

    def delete(self, template_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> None:
        """Deletes a custom template. Fails with template_in_use while sandboxes use it."""
        self._c._send(calls.template_delete(template_id, idempotency_key, timeout))


class Vms(_Group):
    def list(self, *, status: Optional[str] = None, location: Optional[str] = None, label: Optional[str] = None,
             limit: Optional[int] = None, cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.VmPage:
        return self._c._send(calls.vm_list(status=status, location=location, label=label, limit=limit, cursor=cursor,
                                            timeout=timeout))

    def iter(self, *, status: Optional[str] = None, location: Optional[str] = None, label: Optional[str] = None,
             limit: Optional[int] = None, timeout: Optional[float] = None) -> Iterator[t.Vm]:
        return self._c._iter(lambda cur: calls.vm_list(status=status, location=location, label=label, limit=limit, cursor=cur, timeout=timeout))

    def get(self, vm_id: str, *, timeout: Optional[float] = None) -> t.Vm:
        return self._c._send(calls.vm_get(vm_id, timeout))

    def create(self, *, name: str, plan_code: str, location: str, image_id: str, hostname: Optional[str] = None,
               ssh_key_ids: Optional[List[str]] = None, password: Optional[str] = None, startup_script_id: Optional[str] = None,
               startup_script: Optional[str] = None, firewall_ids: Optional[List[str]] = None, private_network_id: Optional[str] = None,
               backup_add_on: Optional[bool] = None, labels: Optional[JSON] = None, accept_windows_byol: Optional[bool] = None,
               start_now: Optional[StartNow] = None, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        """Orders a server and starts billing it. The API requires an Idempotency-Key; one is generated when you pass none.

        `start_now` is for personal accounts: pass `{"wordingVersion": ...}` when the person ordering agrees that the service starts now
        and that they pay for the days used if they cancel within 14 days. The SDK never sends it by itself; without it the API
        raises `ConsentRequiredError`."""
        return self._c._send(calls.vm_create(name=name, plan_code=plan_code, location=location, image_id=image_id, hostname=hostname,
                                              ssh_key_ids=ssh_key_ids, password=password, startup_script_id=startup_script_id,
                                              startup_script=startup_script, firewall_ids=firewall_ids,
                                              private_network_id=private_network_id, backup_add_on=backup_add_on, labels=labels,
                                              accept_windows_byol=accept_windows_byol, start_now=start_now,
                                              idempotency_key=idempotency_key,
                                              timeout=timeout))

    def update(self, vm_id: str, *, name: Optional[str] = None, labels: Optional[JSON] = None, protected: Optional[bool] = None,
               idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.Vm:
        return self._c._send(calls.vm_update(vm_id, name=name, labels=labels, protected=protected, idempotency_key=idempotency_key,
                                              timeout=timeout))

    def delete(self, vm_id: str, confirm_name: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        """Deletes the server now. confirm_name must equal the server's name."""
        return self._c._send(calls.vm_delete(vm_id, confirm_name, idempotency_key, timeout))

    def start(self, vm_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        return self._c._send(calls.vm_action(vm_id, "start", None, idempotency_key, timeout))

    def stop(self, vm_id: str, *, force: Optional[bool] = None, idempotency_key: Optional[str] = None,
             timeout: Optional[float] = None) -> t.VmActionAccepted:
        body = {} if force is None else {"force": force}
        return self._c._send(calls.vm_action(vm_id, "stop", body, idempotency_key, timeout))

    def restart(self, vm_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        return self._c._send(calls.vm_action(vm_id, "restart", None, idempotency_key, timeout))

    def resize(self, vm_id: str, *, plan_code: str, confirm_restart: bool, start_now: Optional[StartNow] = None,
               idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        """Changes the plan of a server.

        `start_now` is for personal accounts, for an upgrade while the subscription's `cancelUntil` is set: the person ordering agrees
        that the service starts now and that they pay for the days used if they cancel within 14 days. The SDK never sends it by itself."""
        body: dict[str, Any] = {"planCode": plan_code, "confirmRestart": confirm_restart}
        if start_now is not None:
            body["startNow"] = dict(start_now)
        return self._c._send(calls.vm_action(vm_id, "resize", body, idempotency_key, timeout))

    def actions(self, vm_id: str, *, limit: Optional[int] = None, cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionPage:
        return self._c._send(calls.vm_actions(vm_id, limit, cursor, timeout))

    def plans(self, *, currency: Optional[str] = None, location: Optional[str] = None, timeout: Optional[float] = None) -> List[t.VmPlan]:
        return self._c._send(calls.vm_plans(currency, location, timeout))

    def images(self, *, kind: Optional[str] = None, os_family: Optional[str] = None, timeout: Optional[float] = None) -> List[t.Image]:
        return self._c._send(calls.vm_images(kind, os_family, timeout))

    def locations(self, *, timeout: Optional[float] = None) -> List[t.Location]:
        return self._c._send(calls.vm_locations(timeout))


class Billing(_Group):
    def account(self, *, timeout: Optional[float] = None) -> t.BillingAccount:
        """Balance and billing state. Needs the billing:read scope."""
        return self._c._send(calls.billing_account(timeout))

    def status(self, *, timeout: Optional[float] = None) -> t.BillingStatus:
        return self._c._send(calls.billing_status(timeout))

    def spend_caps(self, *, timeout: Optional[float] = None) -> t.SpendCapList:
        """Spend caps for usage (sandboxes, CI), as {"data": [...]}. Needs the billing:read scope."""
        return self._c._send(calls.billing_spend_caps(timeout))

    def usage(self, *, from_: Optional[str] = None, to: Optional[str] = None, group_by: Optional[str] = None,
              product_scope: Optional[str] = None, timeout: Optional[float] = None) -> t.UsageSummary:
        return self._c._send(calls.billing_usage(from_=from_, to=to, group_by=group_by, product_scope=product_scope,
                                                  timeout=timeout))


class Ci(_Group):
    def list_jobs(self, *, status: Optional[str] = None, repository: Optional[str] = None, size: Optional[str] = None,
                  from_: Optional[str] = None, to: Optional[str] = None, limit: Optional[int] = None, cursor: Optional[str] = None,
                  timeout: Optional[float] = None) -> t.CiJobPage:
        return self._c._send(calls.ci_list_jobs(status=status, repository=repository, size=size, from_=from_, to=to, limit=limit,
                                                 cursor=cursor, timeout=timeout))

    def iter_jobs(self, *, status: Optional[str] = None, repository: Optional[str] = None, size: Optional[str] = None,
                  from_: Optional[str] = None, to: Optional[str] = None, limit: Optional[int] = None,
                  timeout: Optional[float] = None) -> Iterator[t.CiJob]:
        return self._c._iter(lambda cur: calls.ci_list_jobs(status=status, repository=repository, size=size, from_=from_, to=to,
                                                            limit=limit, cursor=cur, timeout=timeout))

    def get_job(self, job_id: str, *, timeout: Optional[float] = None) -> t.CiJob:
        return self._c._send(calls.ci_get_job(job_id, timeout))

    def usage(self, *, from_: Optional[str] = None, to: Optional[str] = None, group_by: Optional[str] = None,
              timeout: Optional[float] = None) -> t.CiUsage:
        return self._c._send(calls.ci_usage(from_=from_, to=to, group_by=group_by, timeout=timeout))


class Account(_Group):
    def org(self, *, timeout: Optional[float] = None) -> t.Organization:
        """The organization the API key belongs to."""
        return self._c._send(calls.account_org(timeout))


class VMArea(_Base):
    """Synchronous client. Use as a context manager, or call close()."""

    def __init__(self, api_key: Optional[str] = None, *, base_url: Optional[str] = None, max_retries: int = 2, retry_base_delay: float = 0.5,
                 retry_max_delay: float = 30.0, timeout: Optional[float] = None, headers: Optional[Mapping[str, str]] = None,
                 transport: Optional[httpx.BaseTransport] = None) -> None:
        super().__init__(api_key, base_url, max_retries, retry_base_delay, retry_max_delay, timeout, headers)
        self._http = httpx.Client(transport=transport)
        self.sandboxes = Sandboxes(self)
        self.templates = Templates(self)
        self.vms = Vms(self)
        self.billing = Billing(self)
        self.ci = Ci(self)
        self.account = Account(self)

    def _send(self, call: Call) -> Any:
        prep = prepare(self._cfg, call)
        for attempt in range(self._cfg.max_retries + 1):
            try:
                resp = self._http.request(**prep.kwargs)
            except httpx.HTTPError as exc:
                if not prep.safe or attempt >= self._cfg.max_retries:
                    raise _wrap_error(exc) from None
                time.sleep(backoff(self._cfg, attempt, None) or 0)
                continue
            if resp.is_success:
                return parse(resp, call.response)
            error = to_error(resp)
            code = None if error.code == "unknown_error" else error.code
            if not retryable(error.status, code, prep.read, prep.keyed) or attempt >= self._cfg.max_retries:
                raise error
            wait = backoff(self._cfg, attempt, error.retry_after_seconds)
            if wait is None:
                raise error
            time.sleep(wait)
        raise AssertionError("unreachable")

    def _iter(self, make: Callable[[Optional[str]], Call]) -> Iterator[Any]:
        cursor: Optional[str] = None
        while True:
            page = self._send(make(cursor))
            yield from page["data"]
            cursor = page.get("nextCursor")
            if not cursor:
                return

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> VMArea:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()
