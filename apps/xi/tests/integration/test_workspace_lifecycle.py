import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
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
    SandboxNotFoundError,
    TlsConfig,
)
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.run import RunId
from xi.domain.session import Session, SessionId
from xi.infrastructure.workbench import MicrosandboxWorkspaces
from xi_sandbox import Sandbox, SandboxConfig, SandboxManager


@pytest.mark.parametrize("phase", ["normal", "boot", "shutdown"])
async def test_named_workspace_awaits_native_stop_future(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    prepared = Mock()

    @asynccontextmanager
    async def prepare(
        env: Sandbox, path: Path, session: Session, run_id: RunId | None
    ) -> AsyncGenerator[str]:
        prepared(env, path, session, run_id)
        yield "plain workspace"

    workspaces = MicrosandboxWorkspaces(
        tmp_path, prepare, https_environment=lambda ca: {"TEST_CA": ca}
    )
    hosts = ("pypi.org", "files.pythonhosted.org") if phase == "normal" else ()
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        EnvironmentSpec(
            "Testing",
            "python:3.11",
            (RepositorySource("example/one"),),
            "[network.allowed_https_hosts]\ninherit=false\nadd=" + json.dumps(hosts),
        ),
        "Workspace",
        "2026-01-01T00:00:00Z",
    )
    entered, release = asyncio.Event(), asyncio.Event()
    loop = asyncio.get_running_loop()
    stopped: asyncio.Future[None] = loop.create_future()
    sandbox = SimpleNamespace()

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
        assert kwargs["env"] == ({"TEST_CA": "/.msb/tls/ca.pem"} if hosts else None)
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
        "xi_sandbox._sandbox_manager.NativeSandbox",
        SimpleNamespace(
            connect_or_create=boot,
            get=AsyncMock(
                side_effect=[
                    SandboxNotFoundError("not created"),
                    SimpleNamespace(id="vm-id"),
                ]
            ),
        ),
    )

    async def run() -> None:
        async with workspaces.attach(RunId("run"), session) as workspace:
            assert workspaces.attached(RunId("run")) == workspace == "plain workspace"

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
    assert (
        json.loads((tmp_path / session.id.value / "boot.json").read_text())[1]
        == "vm-id"
    )
    assert prepared.call_count == (0 if phase == "boot" else 1)


async def test_failed_replacement_boot_retries_from_saved_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from microsandbox import SandboxStatus
    from xi_sandbox._persistent_disk import PersistentDisk

    spec = EnvironmentSpec("Test", "python:3.11", (RepositorySource("example/repo"),))
    session = Session(SessionId("s"), EnvironmentId("e"), spec, "Test", "").with_policy(
        "[network.allowed_https_hosts]\ninherit = false"
    )
    manager = SandboxManager(tmp_path, name_prefix="xi-session-")
    directory = manager.directory(session.id.value)
    directory.mkdir()
    (directory / "sandbox-id").write_text("original-id")
    original = SimpleNamespace(
        name="xi-session-s",
        id="original-id",
        status=SandboxStatus.STOPPED,
        destroy=AsyncMock(),
    )

    async def capture(disk: PersistentDisk, name: str, identity: str) -> None:
        assert (name, identity) == (original.name, original.id)
        disk.directory.mkdir()
        (disk.directory / "original-id").write_text(identity)

    replacement = SimpleNamespace(stop=AsyncMock())
    create = AsyncMock(side_effect=[RuntimeError("Boot failed"), replacement])
    lookup = AsyncMock(
        side_effect=[
            original,
            SandboxNotFoundError("replacement did not boot"),
            SimpleNamespace(id="replacement-id"),
            original,
        ]
    )
    api = "xi_sandbox._sandbox_manager.NativeSandbox"
    monkeypatch.setattr(api, SimpleNamespace(get=lookup, connect_or_create=create))
    monkeypatch.setattr(PersistentDisk, "capture", capture)
    monkeypatch.setattr(
        PersistentDisk, "image", Mock(return_value="saved-session-disk")
    )
    config = SandboxConfig(spec.image, https_hosts=session.https_hosts)
    with pytest.raises(RuntimeError, match="Boot failed"):
        async with manager.open(
            session.id.value, config, initial_https_hosts=spec.https_hosts
        ):
            pytest.fail("Failed boot must not yield a sandbox.")
    original.destroy.assert_not_awaited()

    restarted = SandboxManager(tmp_path, name_prefix="xi-session-")
    async with restarted.open(
        session.id.value, config, initial_https_hosts=spec.https_hosts
    ) as sandbox:
        assert isinstance(sandbox, Sandbox)
    assert [call.kwargs["image"] for call in create.await_args_list] == [
        "saved-session-disk"
    ] * 2
    original.destroy.assert_awaited_once()
    assert json.loads((directory / "boot.json").read_text())[1] == "replacement-id"


async def test_overlapping_deletions_of_a_stopped_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = SandboxManager(tmp_path, name_prefix="xi-session-")
    directory = manager.directory("s")
    directory.mkdir()
    both_lookups = asyncio.Barrier(2)

    async def missing_sandbox(name: str) -> None:
        await both_lookups.wait()
        raise SandboxNotFoundError(name)

    monkeypatch.setattr(
        "xi_sandbox._sandbox_manager.NativeSandbox",
        SimpleNamespace(get=missing_sandbox),
    )
    await asyncio.gather(manager.delete("s"), manager.delete("s"))
    assert not directory.exists()
