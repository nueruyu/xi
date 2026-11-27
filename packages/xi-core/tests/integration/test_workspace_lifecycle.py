import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from xi_core.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi_core.domain.session import Session, SessionId
from xi_core.infrastructure.microsandbox import MicrosandboxWorkspaces


@pytest.mark.parametrize("phase", ["boot", "shutdown"])
async def test_cancellation_waits_to_stop_named_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    workspaces = MicrosandboxWorkspaces(
        tmp_path, author_name="xi", author_email="xi@example.test"
    )
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        EnvironmentSpec("Testing", "python:3.11", (RepositorySource("example/one"),)),
        "Workspace",
        "2026-01-01T00:00:00Z",
    )
    entered, release = asyncio.Event(), asyncio.Event()
    sandbox = SimpleNamespace()
    prepared = AsyncMock(return_value={})

    async def boot(*args: object, **kwargs: object) -> SimpleNamespace:
        if phase == "boot":
            entered.set()
            await release.wait()
        return sandbox

    async def stop(*, timeout: float) -> None:
        if phase == "shutdown":
            entered.set()
            await release.wait()

    sandbox.stop = AsyncMock(side_effect=stop)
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
        task = asyncio.create_task(run())
        await entered.wait()
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    sandbox.stop.assert_awaited_once_with(timeout=30)
    assert (tmp_path / session.id.value / "sandbox-id").read_text() == "vm-id"
    assert prepared.await_count == (0 if phase == "boot" else 1)
