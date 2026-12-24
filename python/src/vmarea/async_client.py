"""Async VMArea client. Generated from client.py by scripts/gen_async.py; do not edit by hand, `--check` in CI fails on drift."""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Callable, List, Mapping, Optional

import httpx

from . import _calls as calls
from . import types as t
from ._core import Call, backoff, parse, prepare, retryable, to_error
from .client import JSON, Bytes, _Base, _hide, _wrap_error
from .params import StartNow


class _AGroup:
    def __init__(self, client: AsyncVMArea) -> None:
        self._c = client


class AsyncSandboxes(_AGroup):
    async def create(self, *, template: Optional[str] = None, vcpu: Optional[int] = None, memory_mib: Optional[int] = None,
               timeout_seconds: Optional[int] = None, on_timeout: Optional[str] = None, auto_resume: Optional[bool] = None,
               env: Optional[JSON] = None, metadata: Optional[JSON] = None, internet_access: Optional[bool] = None,
               egress: Optional[JSON] = None, public_previews: Optional[bool] = None, idempotency_key: Optional[str] = None,
               timeout: Optional[float] = None) -> t.SandboxWithToken:
        """Creates a sandbox. A generated Idempotency-Key makes retries after a network error safe."""
        return _hide(await self._c._send(calls.sandbox_create(template=template, vcpu=vcpu, memory_mib=memory_mib, timeout_seconds=timeout_seconds,
                                                         on_timeout=on_timeout, auto_resume=auto_resume, env=env, metadata=metadata,
                                                         internet_access=internet_access, egress=egress, public_previews=public_previews,
                                                         idempotency_key=idempotency_key, timeout=timeout)), "agentToken")

    async def get(self, sandbox_id: str, *, timeout: Optional[float] = None) -> t.Sandbox:
        return await self._c._send(calls.sandbox_get(sandbox_id, timeout))

    async def list(self, *, status: Optional[str] = None, metadata: Optional[Mapping[str, str]] = None, limit: Optional[int] = None,
             cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.SandboxPage:
        return await self._c._send(calls.sandbox_list(status=status, metadata=metadata, limit=limit, cursor=cursor, timeout=timeout))

    def iter(self, *, status: Optional[str] = None, metadata: Optional[Mapping[str, str]] = None, limit: Optional[int] = None,
             timeout: Optional[float] = None) -> AsyncIterator[t.Sandbox]:
        return self._c._iter(lambda cur: calls.sandbox_list(status=status, metadata=metadata, limit=limit, cursor=cur, timeout=timeout))

    async def update(self, sandbox_id: str, *, timeout_seconds: Optional[int] = None, metadata: Optional[JSON] = None, egress: Optional[JSON] = None,
               on_timeout: Optional[str] = None, auto_resume: Optional[bool] = None, idempotency_key: Optional[str] = None,
               timeout: Optional[float] = None) -> t.Sandbox:
        return await self._c._send(calls.sandbox_update(sandbox_id, timeout_seconds=timeout_seconds, metadata=metadata, egress=egress,
                                                   on_timeout=on_timeout, auto_resume=auto_resume, idempotency_key=idempotency_key,
                                                   timeout=timeout))

    async def set_timeout(self, sandbox_id: str, timeout_seconds: int, **kw: Any) -> t.Sandbox:
        """Sets a running sandbox's remaining lifetime, counted from now."""
        return await self.update(sandbox_id, timeout_seconds=timeout_seconds, **kw)

    async def kill(self, sandbox_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> None:
        """Kills the sandbox and deletes its state. This cannot be undone."""
        await self._c._send(calls.sandbox_kill(sandbox_id, idempotency_key, timeout))

    async def pause(self, sandbox_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.Sandbox:
        return await self._c._send(calls.sandbox_pause(sandbox_id, idempotency_key, timeout))

    async def resume(self, sandbox_id: str, *, timeout_seconds: Optional[int] = None, idempotency_key: Optional[str] = None,
               timeout: Optional[float] = None) -> t.SandboxWithToken:
        return _hide(await self._c._send(calls.sandbox_resume(sandbox_id, timeout_seconds, idempotency_key, timeout)), "agentToken")

    async def exec(self, sandbox_id: str, cmd: str, *, cwd: Optional[str] = None, env: Optional[JSON] = None, user: Optional[str] = None,
             timeout_seconds: Optional[int] = None, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.ExecResult:
        """Runs a command. Not repeated after a network error or a 5xx unless you pass idempotency_key, because it may have run."""
        return await self._c._send(calls.sandbox_exec(sandbox_id, cmd, cwd=cwd, env=env, user=user, timeout_seconds=timeout_seconds,
                                                 idempotency_key=idempotency_key, timeout=timeout))

    async def read_file(self, sandbox_id: str, path: str, *, timeout: Optional[float] = None) -> bytes:
        return await self._c._send(calls.file_read(sandbox_id, path, timeout))

    async def read_text(self, sandbox_id: str, path: str, *, timeout: Optional[float] = None) -> str:
        return (await self.read_file(sandbox_id, path, timeout=timeout)).decode()

    async def write_file(self, sandbox_id: str, path: str, content: Bytes, *, idempotency_key: Optional[str] = None,
                   timeout: Optional[float] = None) -> None:
        """Writes a file, creating parent folders. Up to 100 MiB. Pass idempotency_key to make retries safe."""
        await self._c._send(calls.file_write(sandbox_id, path, content, idempotency_key, timeout))

    async def delete_file(self, sandbox_id: str, path: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> None:
        await self._c._send(calls.file_delete(sandbox_id, path, idempotency_key, timeout))

    async def list_files(self, sandbox_id: str, path: str, *, depth: Optional[int] = None, timeout: Optional[float] = None) -> List[Any]:
        out: t.FileList = await self._c._send(calls.file_list(sandbox_id, path, depth, timeout))
        return out["entries"]

    async def ports(self, sandbox_id: str, *, timeout: Optional[float] = None) -> List[Any]:
        out: t.PortList = await self._c._send(calls.sandbox_ports(sandbox_id, timeout))
        return out["ports"]

    async def create_session(self, sandbox_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.SandboxSession:
        """Credentials for talking to the sandbox's guest agent directly. The token is a secret."""
        return _hide(await self._c._send(calls.sandbox_session(sandbox_id, idempotency_key, timeout)), "agentToken", "trafficToken")

    async def limits(self, *, timeout: Optional[float] = None) -> t.SandboxLimits:
        return await self._c._send(calls.sandbox_limits(timeout))

    async def usage(self, *, from_: str, to: str, group_by: Optional[str] = None, timeout: Optional[float] = None) -> t.SandboxUsage:
        return await self._c._send(calls.sandbox_usage(from_=from_, to=to, group_by=group_by, timeout=timeout))

    def preview_url(self, sandbox: Mapping[str, Any], port: int) -> str:
        """Public URL of a port, built from the sandbox's previewUrlTemplate."""
        return calls.preview_url(sandbox, port)


class AsyncTemplates(_AGroup):
    async def list(self, *, scope: Optional[str] = None, timeout: Optional[float] = None) -> List[t.SandboxTemplate]:
        return await self._c._send(calls.template_list(scope, timeout))

    async def get(self, template_id: str, *, timeout: Optional[float] = None) -> t.SandboxTemplateDetail:
        return await self._c._send(calls.template_get(template_id, timeout))

    async def build_logs(self, template_id: str, build_id: str, *, cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.BuildLogs:
        return await self._c._send(calls.template_build_logs(template_id, build_id, cursor, timeout))

    async def delete(self, template_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> None:
        """Deletes a custom template. Fails with template_in_use while sandboxes use it."""
        await self._c._send(calls.template_delete(template_id, idempotency_key, timeout))


class AsyncVms(_AGroup):
    async def list(self, *, status: Optional[str] = None, location: Optional[str] = None, label: Optional[str] = None,
             limit: Optional[int] = None, cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.VmPage:
        return await self._c._send(calls.vm_list(status=status, location=location, label=label, limit=limit, cursor=cursor,
                                            timeout=timeout))

    def iter(self, *, status: Optional[str] = None, location: Optional[str] = None, label: Optional[str] = None,
             limit: Optional[int] = None, timeout: Optional[float] = None) -> AsyncIterator[t.Vm]:
        return self._c._iter(lambda cur: calls.vm_list(status=status, location=location, label=label, limit=limit, cursor=cur, timeout=timeout))

    async def get(self, vm_id: str, *, timeout: Optional[float] = None) -> t.Vm:
        return await self._c._send(calls.vm_get(vm_id, timeout))

    async def create(self, *, name: str, plan_code: str, location: str, image_id: str, hostname: Optional[str] = None,
               ssh_key_ids: Optional[List[str]] = None, password: Optional[str] = None, startup_script_id: Optional[str] = None,
               startup_script: Optional[str] = None, firewall_ids: Optional[List[str]] = None, private_network_id: Optional[str] = None,
               backup_add_on: Optional[bool] = None, labels: Optional[JSON] = None, accept_windows_byol: Optional[bool] = None,
               start_now: Optional[StartNow] = None, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        """Orders a server and starts billing it. The API requires an Idempotency-Key; one is generated when you pass none.

        `start_now` is for personal accounts: pass `{"wordingVersion": ...}` when the person ordering agrees that the service starts now
        and that they pay for the days used if they cancel within 14 days. The SDK never sends it by itself; without it the API
        raises `ConsentRequiredError`."""
        return await self._c._send(calls.vm_create(name=name, plan_code=plan_code, location=location, image_id=image_id, hostname=hostname,
                                              ssh_key_ids=ssh_key_ids, password=password, startup_script_id=startup_script_id,
                                              startup_script=startup_script, firewall_ids=firewall_ids,
                                              private_network_id=private_network_id, backup_add_on=backup_add_on, labels=labels,
                                              accept_windows_byol=accept_windows_byol, start_now=start_now,
                                              idempotency_key=idempotency_key,
                                              timeout=timeout))

    async def update(self, vm_id: str, *, name: Optional[str] = None, labels: Optional[JSON] = None, protected: Optional[bool] = None,
               idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.Vm:
        return await self._c._send(calls.vm_update(vm_id, name=name, labels=labels, protected=protected, idempotency_key=idempotency_key,
                                              timeout=timeout))

    async def delete(self, vm_id: str, confirm_name: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        """Deletes the server now. confirm_name must equal the server's name."""
        return await self._c._send(calls.vm_delete(vm_id, confirm_name, idempotency_key, timeout))

    async def start(self, vm_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        return await self._c._send(calls.vm_action(vm_id, "start", None, idempotency_key, timeout))

    async def stop(self, vm_id: str, *, force: Optional[bool] = None, idempotency_key: Optional[str] = None,
             timeout: Optional[float] = None) -> t.VmActionAccepted:
        body = {} if force is None else {"force": force}
        return await self._c._send(calls.vm_action(vm_id, "stop", body, idempotency_key, timeout))

    async def restart(self, vm_id: str, *, idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        return await self._c._send(calls.vm_action(vm_id, "restart", None, idempotency_key, timeout))

    async def resize(self, vm_id: str, *, plan_code: str, confirm_restart: bool, start_now: Optional[StartNow] = None,
               idempotency_key: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionAccepted:
        """Changes the plan of a server.

        `start_now` is for personal accounts, for an upgrade while the subscription's `cancelUntil` is set: the person ordering agrees
        that the service starts now and that they pay for the days used if they cancel within 14 days. The SDK never sends it by itself."""
        body: dict[str, Any] = {"planCode": plan_code, "confirmRestart": confirm_restart}
        if start_now is not None:
            body["startNow"] = dict(start_now)
        return await self._c._send(calls.vm_action(vm_id, "resize", body, idempotency_key, timeout))

    async def actions(self, vm_id: str, *, limit: Optional[int] = None, cursor: Optional[str] = None, timeout: Optional[float] = None) -> t.VmActionPage:
        return await self._c._send(calls.vm_actions(vm_id, limit, cursor, timeout))

    async def plans(self, *, currency: Optional[str] = None, location: Optional[str] = None, timeout: Optional[float] = None) -> List[t.VmPlan]:
        return await self._c._send(calls.vm_plans(currency, location, timeout))

    async def images(self, *, kind: Optional[str] = None, os_family: Optional[str] = None, timeout: Optional[float] = None) -> List[t.Image]:
        return await self._c._send(calls.vm_images(kind, os_family, timeout))

    async def locations(self, *, timeout: Optional[float] = None) -> List[t.Location]:
        return await self._c._send(calls.vm_locations(timeout))


class AsyncBilling(_AGroup):
    async def account(self, *, timeout: Optional[float] = None) -> t.BillingAccount:
        """Balance and billing state. Needs the billing:read scope."""
        return await self._c._send(calls.billing_account(timeout))

    async def status(self, *, timeout: Optional[float] = None) -> t.BillingStatus:
        return await self._c._send(calls.billing_status(timeout))

    async def spend_caps(self, *, timeout: Optional[float] = None) -> t.SpendCapList:
        """Spend caps for usage (sandboxes, CI), as {"data": [...]}. Needs the billing:read scope."""
        return await self._c._send(calls.billing_spend_caps(timeout))

    async def usage(self, *, from_: Optional[str] = None, to: Optional[str] = None, group_by: Optional[str] = None,
              product_scope: Optional[str] = None, timeout: Optional[float] = None) -> t.UsageSummary:
        return await self._c._send(calls.billing_usage(from_=from_, to=to, group_by=group_by, product_scope=product_scope,
                                                  timeout=timeout))


class AsyncCi(_AGroup):
    async def list_jobs(self, *, status: Optional[str] = None, repository: Optional[str] = None, size: Optional[str] = None,
                  from_: Optional[str] = None, to: Optional[str] = None, limit: Optional[int] = None, cursor: Optional[str] = None,
                  timeout: Optional[float] = None) -> t.CiJobPage:
        return await self._c._send(calls.ci_list_jobs(status=status, repository=repository, size=size, from_=from_, to=to, limit=limit,
                                                 cursor=cursor, timeout=timeout))

    def iter_jobs(self, *, status: Optional[str] = None, repository: Optional[str] = None, size: Optional[str] = None,
                  from_: Optional[str] = None, to: Optional[str] = None, limit: Optional[int] = None,
                  timeout: Optional[float] = None) -> AsyncIterator[t.CiJob]:
        return self._c._iter(lambda cur: calls.ci_list_jobs(status=status, repository=repository, size=size, from_=from_, to=to,
                                                            limit=limit, cursor=cur, timeout=timeout))

    async def get_job(self, job_id: str, *, timeout: Optional[float] = None) -> t.CiJob:
        return await self._c._send(calls.ci_get_job(job_id, timeout))

    async def usage(self, *, from_: Optional[str] = None, to: Optional[str] = None, group_by: Optional[str] = None,
              timeout: Optional[float] = None) -> t.CiUsage:
        return await self._c._send(calls.ci_usage(from_=from_, to=to, group_by=group_by, timeout=timeout))


class AsyncAccount(_AGroup):
    async def org(self, *, timeout: Optional[float] = None) -> t.Organization:
        """The organization the API key belongs to."""
        return await self._c._send(calls.account_org(timeout))


class AsyncVMArea(_Base):
    """Asynchronous client. Use as an async context manager, or await aclose()."""

    def __init__(self, api_key: Optional[str] = None, *, base_url: Optional[str] = None, max_retries: int = 2, retry_base_delay: float = 0.5,
                 retry_max_delay: float = 30.0, timeout: Optional[float] = None, headers: Optional[Mapping[str, str]] = None,
                 transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        super().__init__(api_key, base_url, max_retries, retry_base_delay, retry_max_delay, timeout, headers)
        self._http = httpx.AsyncClient(transport=transport)
        self.sandboxes = AsyncSandboxes(self)
        self.templates = AsyncTemplates(self)
        self.vms = AsyncVms(self)
        self.billing = AsyncBilling(self)
        self.ci = AsyncCi(self)
        self.account = AsyncAccount(self)

    async def _send(self, call: Call) -> Any:
        prep = prepare(self._cfg, call)
        for attempt in range(self._cfg.max_retries + 1):
            try:
                resp = await self._http.request(**prep.kwargs)
            except httpx.HTTPError as exc:
                if not prep.safe or attempt >= self._cfg.max_retries:
                    raise _wrap_error(exc) from None
                await asyncio.sleep(backoff(self._cfg, attempt, None) or 0)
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
            await asyncio.sleep(wait)
        raise AssertionError("unreachable")

    async def _iter(self, make: Callable[[Optional[str]], Call]) -> AsyncIterator[Any]:
        cursor: Optional[str] = None
        while True:
            page = await self._send(make(cursor))
            for item in page["data"]:
                yield item
            cursor = page.get("nextCursor")
            if not cursor:
                return

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> AsyncVMArea:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
