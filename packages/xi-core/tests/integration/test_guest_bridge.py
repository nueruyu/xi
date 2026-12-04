import asyncio
import re
from http import HTTPStatus
from typing import cast
from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import web
from xi_core.domain.environment_policy import WebResearchPolicy
from xi_core.domain.run import RunId
from xi_core.infrastructure.workbench._guest_tools import guest_tools_bridge
from xi_core.infrastructure.xic import XicRequestHandler
from xi_git.exceptions import GitCommandError
from xi_sandbox import Environment
from xi_sandbox.guest_bridge import Reply, Request


async def test_disconnect_releases_run_queue_and_github_uses_its_own_route() -> None:
    entered, cancelled = asyncio.Event(), asyncio.Event()
    read = AsyncMock()

    async def read_file(
        run: RunId, repo: str, path: str, start: int, count: int
    ) -> str:
        assert run == RunId("run") and repo == "example/one"
        if path == "slow":
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        return path

    read.execute.side_effect = read_file
    xic = XicRequestHandler(
        RunId("run"),
        WebResearchPolicy("disabled"),
        read,
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
    )

    async def github(request: Request, data: bytes, repo: str | None) -> Reply:
        assert request.service == "api"
        assert request.headers == {}
        assert repo == "example/one"
        return Reply(200, "text/plain", b"github")

    bridge = guest_tools_bridge(
        Mock(spec=Environment), {"xic": xic.handle, "api": github}
    )

    async def call(key: str, file: str | None = None) -> web.Response:
        body = f"2\n4:read{len(file)}:{file}".encode() if file else b""
        request = Mock(
            spec=web.Request,
            raw_path=f"/_xi/{key}/xic" if file else "/user",
            method="POST",
            content_length=len(body),
            headers={"Authorization": "token " + key},
            read=AsyncMock(return_value=body),
        )
        return await bridge.dispatch(cast(web.Request, request))

    async with asyncio.timeout(5), bridge.command("example/one", "true") as command:
        match = re.search(r"XI_SHELL_KEY=([0-9a-f]+)", command)
        assert match
        key = match[1]
        slow = asyncio.create_task(call(key, "slow"))
        await entered.wait()
        abandoned = asyncio.create_task(call(key, "abandoned"))
        await asyncio.sleep(0)
        abandoned.cancel()
        with pytest.raises(asyncio.CancelledError):
            await abandoned
        next_call = asyncio.create_task(call(key, "next"))
        assert (await call(key)).body == b"github"
        assert read.execute.await_count == 1
        slow.cancel()
        assert (await next_call).body == b"next\n"
        assert cancelled.is_set() and read.execute.await_count == 2
    assert (await call(key)).status == 403


@pytest.mark.parametrize(
    ("method", "body"),
    [
        ("push", b"1\n4:push"),
        ("open_pull_request", b"2\n19:create-pull-request4:Test"),
    ],
)
async def test_xic_publication_returns_safe_git_diagnostic(
    method: str, body: bytes
) -> None:
    publication = Mock()
    error = GitCommandError(
        "Push GitHub branch",
        "Updating the remote branch would not be a fast-forward.",
        exit_code=1,
    )
    setattr(publication, method, AsyncMock(side_effect=error))
    xic = XicRequestHandler(
        RunId("run"),
        WebResearchPolicy("disabled"),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        publication,
    )
    bridge = guest_tools_bridge(Mock(spec=Environment), {"xic": xic.handle})
    async with bridge.command("example/one", "true") as command:
        match = re.search(r"XI_SHELL_KEY=([0-9a-f]+)", command)
        assert match
        request = Mock(
            spec=web.Request,
            raw_path=f"/_xi/{match[1]}/xic",
            method="POST",
            content_length=len(body),
            headers={},
            read=AsyncMock(return_value=body),
        )
        response = await bridge.dispatch(cast(web.Request, request))

    assert response.status == HTTPStatus.BAD_GATEWAY
    assert response.reason == str(error)
    assert response.text == f"{error}\n"
