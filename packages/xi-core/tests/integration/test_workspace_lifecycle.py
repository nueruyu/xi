import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from microsandbox import (
    Action,
    Destination,
    Network,
    NetworkPolicy,
    Protocol,
    Rule,
    TlsConfig,
)
from xi_core.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi_core.domain.session import Session, SessionId
from xi_core.infrastructure.microsandbox import MicrosandboxWorkspaces


@pytest.mark.parametrize("phase", ["normal", "boot", "shutdown"])
async def test_named_workspace_awaits_native_stop_future(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    workspaces = MicrosandboxWorkspaces(
        tmp_path, author_name="xi", author_email="xi@example.test"
    )
    hosts = ("pypi.org", "files.pythonhosted.org") if phase == "normal" else ()
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        EnvironmentSpec(
            "Testing", "python:3.11", (RepositorySource("example/one"),), hosts
        ),
        "Workspace",
        "2026-01-01T00:00:00Z",
    )
    entered, release = asyncio.Event(), asyncio.Event()
    loop = asyncio.get_running_loop()
    stopped: asyncio.Future[None] = loop.create_future()
    sandbox = SimpleNamespace()
    prepared = AsyncMock(return_value={})

    async def boot(*args: object, **kwargs: object) -> SimpleNamespace:
        expected = (
            Network(
                tls=TlsConfig(),
                policy=NetworkPolicy(
                    default_ingress=Action.DENY,
                    default_egress=Action.DENY,
                    rules=(
                        *Rule.allow_dns(),
                        *(
                            Rule.allow(
                                destination=Destination.domain(host),
                                protocol=Protocol.TCP,
                                port=443,
                            )
                            for host in hosts
                        ),
                    ),
                ),
            )
            if hosts
            else Network.none()
        )
        assert kwargs["network"] == expected
        assert kwargs["env"] == (
            {"PIP_CERT": "/.msb/tls/ca.pem", "UV_SYSTEM_CERTS": "true"}
            if hosts
            else None
        )
        if phase == "boot":
            entered.set()
            await release.wait()
        return sandbox

    def stop(*, timeout: float) -> asyncio.Future[None]:
        # The native SDK returns a Future even though its stub says async def.
        if phase == "shutdown":
            entered.set()
        else:
            loop.call_soon(stopped.set_result, None)
        return stopped

    sandbox.stop = Mock(side_effect=stop)
    monkeypatch.setattr(
        "xi_core.infrastructure.microsandbox._workspaces.Sandbox",
        SimpleNamespace(
            connect_or_create=boot,
            get=AsyncMock(return_value=SimpleNamespace(id="vm-id")),
        ),
    )
    monkeypatch.setattr(workspaces, "_prepare", prepared)

    async def run() -> None:
        async with workspaces.open(session):
            pass

    async with asyncio.timeout(5):
        if phase == "normal":
            await run()
        else:
            task = asyncio.create_task(run())
            await entered.wait()
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
            if phase == "boot":
                release.set()
            else:
                assert not stopped.cancelled()
                stopped.set_result(None)
            with pytest.raises(asyncio.CancelledError):
                await task

    sandbox.stop.assert_called_once_with(timeout=30)
    assert stopped.done() and not stopped.cancelled()
    assert (tmp_path / session.id.value / "sandbox-id").read_text() == "vm-id"
    assert prepared.await_count == (0 if phase == "boot" else 1)
