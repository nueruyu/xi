import asyncio
import json
import struct
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock

from xi_core.domain.environment_policy import WebResearchPolicy
from xi_core.domain.run import RunId
from xi_core.environment import Environment, GuestProcess
from xi_core.infrastructure.guest_bridge import GuestBridge, Reply, Request
from xi_core.infrastructure.xic import XicRequestHandler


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
        return Reply(200, "text/plain", b"github")

    env = Mock(spec=Environment)
    incoming: asyncio.Queue[bytes] = asyncio.Queue()
    outgoing: asyncio.Queue[bytes] = asyncio.Queue()

    async def stream() -> AsyncGenerator[bytes]:
        while True:
            yield await incoming.get()

    @asynccontextmanager
    async def open_process(argv: Sequence[str]) -> AsyncGenerator[GuestProcess]:
        yield GuestProcess(stream(), outgoing.put)

    env.open_process = open_process

    def frame(service: str, id: int = 0, path: str = "") -> None:
        meta = json.dumps(
            {
                "service": service,
                "id": id,
                "port": 3000,
                "method": "POST",
                "path": "/_xic",
            }
        ).encode()
        data = (
            json.dumps({"args": ["read", path], "input": ""}).encode() if path else b""
        )
        incoming.put_nowait(struct.pack("!II", len(meta), len(data)) + meta + data)

    async def take_reply(id: int) -> bytes:
        header = await outgoing.get()
        assert json.loads(header[8:])["id"] == id
        return await outgoing.get()

    bridge = GuestBridge(env, {"xic": xic.handle, "api": github})
    frame("ready")
    async with asyncio.timeout(5), bridge.command("example/one", "true"):
        frame("xic", 1, "slow")
        await entered.wait()
        frame("xic", 2, "abandoned")
        frame("cancel", 2)
        frame("xic", 3, "next")
        frame("api", 4)
        assert await take_reply(4) == b"github"
        assert read.execute.await_count == 1
        frame("cancel", 1)
        assert await take_reply(3) == b"next\n"
        assert cancelled.is_set() and read.execute.await_count == 2
