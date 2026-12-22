"""Runs the official compatible Python package against the compat endpoints of the real API code (fake runtime and agent)."""
import asyncio
import json
import os
import urllib.request
from pathlib import Path

import pytest
from e2b import AsyncSandbox, Sandbox
from e2b.exceptions import AuthenticationException, NotFoundException, SandboxException

path = os.environ.get("VMAREA_TEST_ENV")
pytestmark = pytest.mark.skipif(not path, reason="set VMAREA_TEST_ENV (integration/run.sh)")


@pytest.fixture(scope="module")
def cfg():
    env = json.loads(Path(path).read_text())
    req = urllib.request.Request(env["controlUrl"] + "/org", data=b"{}", method="POST")
    org = json.load(urllib.request.urlopen(req))
    return dict(api_key=org["apiKey"], api_url=env["compatUrl"], sandbox_url=env["agentUrl"], request_timeout=10)


def test_lifecycle(cfg):
    s = Sandbox.create("base", timeout=120, metadata={"team": "x"}, **cfg)
    info = s.get_info()
    assert info.state.value == "running" and info.metadata == {"team": "x"} and info.cpu_count == 2
    assert s.sandbox_id in [i.sandbox_id for i in Sandbox.list(**cfg).next_items()]
    s.set_timeout(300)
    assert Sandbox.pause(s.sandbox_id, **cfg) is True
    assert Sandbox.get_info(s.sandbox_id, **cfg).state.value == "paused"
    again = Sandbox.connect(s.sandbox_id, **cfg)
    assert again.sandbox_id == s.sandbox_id
    assert s.kill() is True
    assert Sandbox.kill("nope", **cfg) is False


def test_errors(cfg):
    with pytest.raises(AuthenticationException):
        Sandbox.create("base", **{**cfg, "api_key": "nope"})
    with pytest.raises(SandboxException, match="template does not exist"):
        Sandbox.create("does-not-exist", **cfg)
    with pytest.raises((NotFoundException, SandboxException)):
        Sandbox.connect("nope", **cfg)


def test_commands_and_files_listing_through_the_fake_agent(cfg):
    s = Sandbox.create("base", **cfg)
    assert s.commands.run("echo hello").stdout == "hello\n"
    assert [e.name for e in s.files.list("/tmp")] == ["main.py", "src", "link"]
    assert s.get_host(3000) == f"3000-{s.sandbox_id}.vmarea.app"
    s.kill()


def test_async_client(cfg):
    async def go():
        s = await AsyncSandbox.create("base", **cfg)
        assert (await s.commands.run("echo async")).stdout == "async\n"
        assert await s.kill() is True

    asyncio.run(go())


def test_api_bug_killed_sandbox_still_reports_running(cfg):
    s = Sandbox.create("base", **cfg)
    s.kill()
    info = Sandbox.get_info(s.sandbox_id, **cfg)
    assert info.state.value == "running", "the API now answers 404 for killed sandboxes: remove this test and the README caveat"


def test_fake_agent_gaps(cfg):
    s = Sandbox.create("base", **cfg)
    with pytest.raises(Exception):
        s.is_running()
    s.files.write("/tmp/a.txt", "hello")
    assert "Content-Disposition: form-data" in s.files.read("/tmp/a.txt")
    s.kill()
