import asyncio
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from xi.domain.environment_config import DEFAULT_IMAGE
from xi.infrastructure.workbench._guest_tools import open_guest_tools
from xi_sandbox import SandboxConfig, SandboxManager
from xi_sandbox.guest_bridge import Reply, Request

pytestmark = pytest.mark.sandbox_e2e


async def test_default_image_transfers_large_response_while_another_client_waits() -> (
    None
):
    entered, release = asyncio.Event(), asyncio.Event()
    data = bytes(range(256)) * 4096

    async def handle(request: Request, body: bytes, repository: str | None) -> Reply:
        if body == b"1\n4:wait":
            entered.set()
            await release.wait()
            return Reply(200, "text/plain", b"done")
        assert body == b"1\n5:bytes"
        return Reply(200, "application/octet-stream", data)

    with TemporaryDirectory(prefix="xi-vs-") as directory:
        socket = Path(directory) / "host.sock"
        async with SandboxManager.temporary(
            SandboxConfig(DEFAULT_IMAGE, bridge_socket=socket)
        ) as env:
            async with (
                open_guest_tools(env, {"xic": handle}) as bridge,
                bridge.command(None, "xic wait") as wait,
            ):
                first = asyncio.create_task(env.execute(["sh", "-ec", wait]))
                try:
                    async with asyncio.timeout(15):
                        await entered.wait()
                        async with bridge.command(
                            None, "xic bytes > /tmp/reply && sha256sum /tmp/reply"
                        ) as cmd:
                            result = await env.execute(["sh", "-ec", cmd])
                        assert result.exit_code == 0, result.stderr
                        assert (
                            result.stdout.split()[0].decode()
                            == hashlib.sha256(data).hexdigest()
                        )
                finally:
                    release.set()
                    result = await first
                assert result.stdout == b"done"
