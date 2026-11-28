import asyncio
import json
import platform
import shutil
import struct
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from importlib.resources import files
from pathlib import Path

import httpx
from microsandbox import ExecEventType, ExecHandle, MicrosandboxError, Sandbox, Stdin
from pydantic import TypeAdapter, ValidationError

from ...environment import Environment
from ..github._proxy import MAX_TRANSFER, GitHubProxy, ProxyReply, ProxyRequest

_DIRECTORY = "/tmp/xi-github"
SHELL_GITHUB_ENV = (
    'export PATH=/tmp/xi-github/bin:"$PATH" GH_CONFIG_DIR=/tmp/xi-github/config '
    "GH_TOKEN=xi-guest-relay GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1; "
)


async def _frames(handle: ExecHandle) -> AsyncGenerator[tuple[bytes, bytes]]:
    buffer = bytearray()
    async for event in handle:
        if event.event_type != ExecEventType.STDOUT:
            continue
        buffer.extend(event.data or b"")
        while len(buffer) >= 8:
            header, size = struct.unpack_from("!II", buffer)
            if header > 16384 or size > MAX_TRANSFER:
                raise ValueError("Invalid guest proxy frame.")
            end = 8 + header + size
            if len(buffer) < end:
                break
            result = bytes(buffer[8 : 8 + header]), bytes(buffer[8 + header : end])
            del buffer[:end]
            yield result


async def prepare_github_cli(env: Environment) -> bool:
    result = await env.execute(
        ["mkdir", "-p", _DIRECTORY + "/bin", _DIRECTORY + "/config"]
    )
    if result.exit_code:
        raise RuntimeError("Could not prepare the guest GitHub proxy.")
    await env.write(
        _DIRECTORY + "/config/config.yml",
        f"http_unix_socket: {_DIRECTORY}/github.sock\n".encode(),
    )
    if (await env.execute(["sh", "-c", "command -v python3 >/dev/null"])).exit_code:
        await env.write(
            _DIRECTORY + "/bin/git-remote-xi",
            b'#!/bin/sh\necho "The GitHub transport requires Python 3 in the guest image." >&2\nexit 1\n',
        )
        if (
            await env.execute(["chmod", "755", _DIRECTORY + "/bin/git-remote-xi"])
        ).exit_code:
            raise RuntimeError("Could not configure Git transport.")
        return False
    # The standard Python guest image already has Git. Reuse the host gh on a
    # matching Linux architecture when the selected guest image lacks gh.
    arch = await env.execute(
        [
            "sh",
            "-c",
            "command -v gh >/dev/null || test -x /tmp/xi-github/bin/gh || uname -m",
        ]
    )
    binary = shutil.which("gh")
    if (
        binary
        and platform.system() == "Linux"
        and arch.stdout.strip().decode() == platform.machine()
    ):
        await env.copy_from_host(Path(binary), _DIRECTORY + "/bin/gh")
        if (await env.execute(["chmod", "755", _DIRECTORY + "/bin/gh"])).exit_code:
            raise RuntimeError("Could not install the GitHub CLI in the guest.")
    return True


@asynccontextmanager
async def github_bridge(
    sandbox: Sandbox, env: Environment, proxy: GitHubProxy, repository: str | None
) -> AsyncGenerator[None]:
    source = (
        files("xi_core.infrastructure.microsandbox")
        .joinpath("github_bridge.py.txt")
        .read_text()
    )
    handle = await sandbox.exec_stream(
        "python3", ["-I", "-u", "-c", source, _DIRECTORY], stdin=Stdin.pipe()
    )
    sink = handle.take_stdin()
    frames = _frames(handle)
    try:
        if sink is None:
            raise RuntimeError("The guest GitHub relay has no input.")
        async with asyncio.timeout(15):
            metadata, _ = await anext(frames, (b"{}", b""))
        port = TypeAdapter(dict[str, int]).validate_json(metadata).get("port", 0)
        if not 0 < port < 65536:
            raise RuntimeError(
                "Could not start the guest GitHub relay. The image requires Python 3."
            )
        script = f'#!/bin/sh\nexec git remote-http "$1" "http://127.0.0.1:{port}/${{2#https://github.com/}}"\n'
        await env.write(_DIRECTORY + "/bin/git-remote-xi", script.encode())
        if (
            await env.execute(["chmod", "755", _DIRECTORY + "/bin/git-remote-xi"])
        ).exit_code:
            raise RuntimeError("Could not install Git transport.")

        async def serve() -> None:
            assert sink is not None
            async for header, body in frames:
                try:
                    reply = await proxy.handle(
                        ProxyRequest.model_validate_json(header),
                        body,
                        repository=repository,
                    )
                except (ValueError, PermissionError, KeyError, RecursionError) as error:
                    # Validation details may contain untrusted input. Return a generic
                    # protocol error for malformed model data.

                    message = (
                        "Invalid request."
                        if isinstance(error, ValidationError)
                        else str(error)
                    )
                    reply = ProxyReply(403, "text/plain", message.encode()[:2048])
                except (httpx.HTTPError, RuntimeError):
                    reply = ProxyReply(
                        502,
                        "text/plain",
                        b"Check host GitHub authentication and connectivity.",
                    )
                meta = json.dumps(
                    {"status": reply.status, "content_type": reply.content_type}
                ).encode()
                await sink.write(struct.pack("!II", len(meta), len(reply.data)) + meta)
                for offset in range(0, len(reply.data), 65536):
                    await sink.write(reply.data[offset : offset + 65536])

        task = asyncio.create_task(serve())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
    finally:
        if sink is not None:
            with suppress(MicrosandboxError):
                await sink.close()
        with suppress(MicrosandboxError):
            await handle.kill()
        with suppress(MicrosandboxError):
            async with asyncio.timeout(5):
                await handle.wait()
        await frames.aclose()
