import asyncio
from unittest.mock import Mock

import pytest
from xi_core.infrastructure.workbench import (
    GitWorkspace,
    _repository_files,
)
from xi_core.infrastructure.workbench._repositories import PreparedRepository
from xi_sandbox import Environment


async def test_read_that_installs_a_checkout_waits_for_workspace_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writing, release, preparing = asyncio.Event(), asyncio.Event(), asyncio.Event()
    ready = Mock(spec=PreparedRepository, guest_path="/workspace/ready")
    new = Mock(spec=PreparedRepository, guest_path="/workspace/new")

    async def patch(env: Environment, root: str, content: str) -> str:
        writing.set()
        await release.wait()
        return "applied"

    async def prepare(slug: str) -> PreparedRepository:
        preparing.set()
        return new

    monkeypatch.setattr(_repository_files, "apply_patch", patch)
    workspace = GitWorkspace(
        Mock(spec=Environment), {"ready": ready}, prepare_repository=prepare
    )
    async with asyncio.timeout(2):
        writer = asyncio.create_task(workspace.apply_patch("ready", "edit"))
        await writing.wait()
        checkout = asyncio.create_task(workspace.repository("new"))
        await asyncio.sleep(0)
        assert not preparing.is_set()
        assert await workspace.repository("ready") is ready
        release.set()
        assert await writer == "applied"
        assert await checkout is new
