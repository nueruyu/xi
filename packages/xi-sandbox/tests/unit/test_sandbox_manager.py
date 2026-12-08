import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from microsandbox import SandboxStatus
from xi_sandbox import Sandbox, SandboxConfig, SandboxManager
from xi_sandbox._persistent_disk import PersistentDisk


async def test_legacy_boot_record_is_upgraded_without_recreating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = SandboxManager(tmp_path)
    directory = manager.directory("demo")
    directory.mkdir()
    endpoint = tmp_path / "bridge.sock"
    record = directory / "boot.json"
    record.write_text(json.dumps(["xi-demo", "original", [], str(endpoint)]))

    native = SimpleNamespace(stop=AsyncMock())
    handle = SimpleNamespace(
        id="original",
        status=SandboxStatus.STOPPED,
        connect_or_start=AsyncMock(return_value=native),
    )
    create = AsyncMock()
    monkeypatch.setattr(
        "xi_sandbox._sandbox_manager.NativeSandbox",
        SimpleNamespace(get=AsyncMock(return_value=handle), connect_or_create=create),
    )
    config = SandboxConfig("python:3.11", bridge_socket=endpoint)

    async with manager.open("demo", config) as sandbox:
        assert isinstance(sandbox, Sandbox)
        with pytest.raises(RuntimeError, match="already open"):
            async with manager.open("demo", config):
                pytest.fail("An already open sandbox must not be reopened.")

    handle.connect_or_start.assert_awaited_once_with(detached=True)
    native.stop.assert_awaited_once()
    create.assert_not_awaited()
    assert json.loads(record.read_text())[:7] == [
        "xi-demo",
        "original",
        [],
        str(endpoint),
        "python:3.11",
        2,
        1024,
    ]


async def test_resource_change_preserves_disk_and_reuses_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = SandboxManager(tmp_path)
    directory = manager.directory("demo")
    directory.mkdir()
    endpoint = tmp_path / "bridge.sock"
    record = directory / "boot.json"
    record.write_text(json.dumps(["xi-demo", "original", [], str(endpoint)]))

    original = SimpleNamespace(
        name="xi-demo", id="original", status=SandboxStatus.STOPPED, destroy=AsyncMock()
    )
    native = SimpleNamespace(stop=AsyncMock())
    replacement = SimpleNamespace(
        id="replacement",
        status=SandboxStatus.STOPPED,
        connect_or_start=AsyncMock(return_value=native),
    )
    create = AsyncMock(return_value=native)
    lookup = AsyncMock(side_effect=[original, replacement, original, replacement])
    monkeypatch.setattr(
        "xi_sandbox._sandbox_manager.NativeSandbox",
        SimpleNamespace(get=lookup, connect_or_create=create),
    )

    async def capture(disk: PersistentDisk, name: str, identity: str) -> None:
        assert (name, identity) == ("xi-demo", "original")
        disk.directory.mkdir()
        (disk.directory / "original-id").write_text(identity)

    monkeypatch.setattr(PersistentDisk, "capture", capture)
    monkeypatch.setattr(PersistentDisk, "image", Mock(return_value="saved-disk"))
    config = SandboxConfig(
        "python:3.11", cpus=4, memory_mib=4096, bridge_socket=endpoint
    )

    async with manager.open("demo", config):
        assert (directory / "disk").exists()
    async with manager.open("demo", config):
        pass

    create.assert_awaited_once()
    assert create.call_args.kwargs["image"] == "saved-disk"
    assert create.call_args.kwargs["cpus"] == 4
    assert create.call_args.kwargs["memory"] == 4096
    original.destroy.assert_awaited_once()
    replacement.connect_or_start.assert_awaited_once()
    assert json.loads(record.read_text())[5:7] == [4, 4096]


async def test_existing_base_image_cannot_be_changed(tmp_path: Path) -> None:
    manager = SandboxManager(tmp_path)
    directory = manager.directory("demo")
    directory.mkdir()
    (directory / "boot.json").write_text(
        json.dumps(["xi-demo", "original", [], None, "python:3.11"])
    )
    with pytest.raises(ValueError, match="cannot change its base image"):
        async with manager.open("demo", SandboxConfig("alpine:3.21")):
            pytest.fail("The base image must not be replaced silently.")
