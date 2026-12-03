import asyncio
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from aiohttp import web
from microsandbox import Network, Sandbox
from xi_core.environment import Environment

pytestmark = pytest.mark.sandbox_e2e

_IMAGE = "docker.io/alpine/socat@sha256:c95c67c1b4860a195bb2ea1351cb8388e1ec1bf4636633ccac7e0d19661ed5fe"


async def test_offline_vsock_roundtrip_concurrency_and_disconnect() -> None:
    waiting, disconnected = asyncio.Event(), asyncio.Event()
    data = bytes(range(256)) * 4096

    async def slow(request: web.Request) -> web.Response:
        waiting.set()
        try:
            await asyncio.Future[None]()
        finally:
            disconnected.set()
        return web.Response()

    async def fast(request: web.Request) -> web.Response:
        return web.Response(body=data)

    app = web.Application()
    app.router.add_get("/slow", slow)
    app.router.add_get("/fast", fast)
    runner = web.AppRunner(app, handler_cancellation=True)
    with TemporaryDirectory(prefix="xi-vs-") as tmp:
        sock = str(Path(tmp) / "host.sock")
        await runner.setup()
        try:
            await web.UnixSite(runner, sock).start()
            async with await Sandbox.create(
                f"xi-vsock-{uuid4().hex}",
                image=_IMAGE,
                network=Network.none(),
                vsock={sock: 5000},
            ) as sandbox:
                env = Environment(sandbox)
                result = await env.execute(["socat", "-V"])
                assert b"WITH_VSOCK" in result.stdout + result.stderr
                async with env.open_process(
                    [
                        "socat",
                        "TCP4-LISTEN:15000,bind=127.0.0.1,reuseaddr,fork",
                        "VSOCK-CONNECT:2:5000",
                    ]
                ):
                    result = await env.execute(
                        [
                            "sh",
                            "-c",
                            "while ! grep -qi ':3A98 ' /proc/net/tcp; do sleep 0.05; done",
                        ],
                        timeout=8,
                    )
                    assert result.exit_code == 0
                    slow_call = asyncio.create_task(
                        env.execute(
                            [
                                "sh",
                                "-c",
                                "echo $$ > /tmp/slow-pid; exec wget -O /dev/null http://127.0.0.1:15000/slow",
                            ],
                            timeout=20,
                        )
                    )
                    try:
                        async with asyncio.timeout(15):
                            await waiting.wait()
                            reply = await env.execute(
                                [
                                    "sh",
                                    "-ec",
                                    "wget -O /tmp/received http://127.0.0.1:15000/fast && sha256sum /tmp/received",
                                ],
                                timeout=8,
                            )
                            assert reply.exit_code == 0, reply.stderr
                            assert (
                                reply.stdout.split()[0].decode()
                                == hashlib.sha256(data).hexdigest()
                            )
                            await env.execute(
                                ["sh", "-c", 'kill "$(cat /tmp/slow-pid)"']
                            )
                            await disconnected.wait()
                    finally:
                        slow_call.cancel()
                        await asyncio.gather(slow_call, return_exceptions=True)
        finally:
            await runner.cleanup()
