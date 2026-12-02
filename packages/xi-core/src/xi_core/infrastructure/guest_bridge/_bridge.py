import asyncio
import json
import struct
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AsyncExitStack, aclosing, asynccontextmanager, suppress
from pathlib import Path
from uuid import uuid4

from ...application._cancellation import complete_before_cancellation
from ...environment import Environment
from ._protocol import Reply, Request, frames

Handler = Callable[[Request, bytes, str | None], Awaitable[Reply]]
BIN = "/tmp/xi-tools/bin"


class GuestBridge:
    def __init__(
        self, env: Environment, handlers: dict[str, Handler], shell_env: str = ""
    ) -> None:
        self._env = env
        self._handlers = handlers
        self._shell_env = shell_env

    async def install(self) -> None:
        arch = (await self._env.execute(["uname", "-m"])).stdout.strip()
        target = {b"x86_64": "amd64", b"aarch64": "arm64"}.get(arch)
        if target is None:
            raise RuntimeError("Unsupported guest architecture for xic.")
        if (await self._env.execute(["mkdir", "-p", BIN, "/workspace"])).exit_code:
            raise RuntimeError("Could not prepare the guest tools directory.")
        await self._env.copy_from_host(
            Path(__file__).parent / "_bin" / f"xic-linux-{target}", BIN + "/xic"
        )
        if (await self._env.execute(["chmod", "755", BIN + "/xic"])).exit_code:
            raise RuntimeError("Could not install xic.")

    @asynccontextmanager
    async def command(
        self, repository: str | None, command: str
    ) -> AsyncGenerator[str]:
        directory = "/tmp/xi-shell-" + uuid4().hex
        async with (
            AsyncExitStack() as cleanup,
            self._env.open_process([BIN + "/xic", "--serve", directory]) as process,
            aclosing(frames(process.stdout)) as incoming,
        ):
            cleanup.push_async_callback(self._remove_directory, directory)
            async with asyncio.timeout(15):
                ready, _ = await anext(incoming)
                if ready.service != "ready" or not ready.port:
                    raise RuntimeError("Guest relay failed to start.")
            write_lock = asyncio.Lock()
            active: dict[int, asyncio.Task[None]] = {}

            async def send(id: int, reply: Reply) -> None:
                meta = json.dumps(
                    {
                        "id": id,
                        "status": reply.status,
                        "content_type": reply.content_type,
                    }
                ).encode()
                async with asyncio.timeout(15), write_lock:
                    await process.write(
                        struct.pack("!II", len(meta), len(reply.data)) + meta
                    )
                    for offset in range(0, len(reply.data), 65536):
                        await process.write(reply.data[offset : offset + 65536])

            async def respond(req: Request, data: bytes) -> None:
                handler = self._handlers.get(req.service)
                try:
                    if handler is None:
                        raise ValueError("This service is unavailable.")
                    reply = await handler(req, data, repository)
                except (ValueError, PermissionError) as error:
                    reply = Reply(
                        403, "text/plain", (str(error)[:2048] + "\n").encode()
                    )
                except Exception:
                    reply = Reply(502, "text/plain", b"Host operation failed.\n")
                await complete_before_cancellation(send(req.id, reply))

            async def serve() -> None:
                async with asyncio.TaskGroup() as group:
                    try:
                        async for request, data in incoming:
                            if request.service == "cancel":
                                if task := active.get(request.id):
                                    task.cancel()
                                continue
                            if (
                                not request.id
                                or request.id in active
                                or len(active) >= 32
                            ):
                                raise ValueError("Invalid guest request sequence.")
                            task = group.create_task(respond(request, data))
                            active[request.id] = task
                            task.add_done_callback(
                                lambda _, key=request.id: active.pop(key, None)
                            )
                    finally:
                        for task in active.values():
                            task.cancel()

            task = asyncio.create_task(serve())
            try:
                yield (
                    f'export PATH={BIN}:"$PATH" XI_GUEST_SOCKET={directory}/guest.sock '
                    f"XI_GIT_PORT={ready.port} GH_CONFIG_DIR={directory}; "
                    + self._shell_env
                    + command
                )
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    async def _remove_directory(self, directory: str) -> None:
        await self._env.execute(["rm", "-rf", "--", directory], timeout=10)
