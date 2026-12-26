"""Starts the real-API harness for integration tests, or reuses one given through VMAREA_TEST_ENV."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

import httpx

HERE = Path(__file__).resolve().parent


def control_plane_dir() -> Optional[Path]:
    d = Path(os.environ.get("CONTROL_PLANE_DIR") or HERE.parents[2] / "control-plane").resolve()
    return d if os.environ.get("VMAREA_HARNESS_DIR") and (d / "node_modules/.bin/tsx").exists() else None


def available() -> bool:
    return bool(os.environ.get("VMAREA_TEST_ENV")) or control_plane_dir() is not None


class Harness:
    def __init__(self, env: dict[str, Any], proc: Optional[subprocess.Popen[bytes]]) -> None:
        self.env = env
        self.proc = proc
        self.api_url: str = env["apiUrl"]
        self.control_url: str = env["controlUrl"]
        self.api_key: str = env["apiKey"]

    def control(self, path: str, body: Optional[dict[str, Any]] = None) -> Any:
        r = httpx.post(self.control_url + path, content=json.dumps(body or {}), timeout=30)
        r.raise_for_status()
        return r.json()

    def new_org(self, **opts: Any) -> dict[str, str]:
        out: dict[str, str] = self.control("/org", opts)
        return out

    def stop(self) -> None:
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def start(extra_env: Optional[dict[str, str]] = None) -> Harness:
    given = os.environ.get("VMAREA_TEST_ENV")
    if given and not extra_env:
        return Harness(json.loads(Path(given).read_text()), None)
    cp = control_plane_dir()
    if cp is None:
        raise RuntimeError("no API to test against: set VMAREA_TEST_ENV")
    out = Path(tempfile.mkdtemp(prefix="vmarea-it-")) / "env.json"
    server = Path(os.environ["VMAREA_HARNESS_DIR"]) / "server.mjs"
    proc = subprocess.Popen([str(cp / "node_modules/.bin/tsx"), str(server), str(out)], env={**os.environ, "CONTROL_PLANE_DIR": str(cp), **(extra_env or {})},
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(240):
        if out.exists() and out.read_text().strip():
            return Harness(json.loads(out.read_text()), proc)
        if proc.poll() is not None:
            raise RuntimeError(f"harness exited early: {(proc.stderr.read() if proc.stderr else b'')[-2000:]!r}")
        time.sleep(1)
    proc.kill()
    raise RuntimeError("harness did not start")
