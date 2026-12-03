from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.resources import as_file, files

from aiohttp import web
from xi_sandbox.environment import Environment
from xi_sandbox.guest_bridge import GuestBridge, Handler

BIN = "/tmp/xi-tools/bin"


def _route(request: web.Request) -> tuple[str, str, str]:
    path = request.raw_path
    if path.startswith("/_xi/"):
        key, _, target = path[5:].partition("/")
        if target == "xic":
            service, path = "xic", "/_xic"
            if request.content_length is None or request.content_length > 1 << 20:
                raise web.HTTPRequestEntityTooLarge(
                    max_size=1 << 20, actual_size=request.content_length or 0
                )
        elif target.startswith("git/"):
            service, path = "git", target[3:]
        else:
            raise web.HTTPNotFound()
    else:
        service = "api"
        key = request.headers.get("Authorization", "").partition(" ")[2]
    return key, service, path


def guest_tools_bridge(env: Environment, handlers: dict[str, Handler]) -> GuestBridge:
    github = "api" in handlers

    def shell_env(port: int, directory: str, key: str) -> str:
        prefix = (
            f'export PATH={BIN}:"$PATH" XI_SHELL_KEY={key} XI_GIT_PORT={port} '
            f"GH_CONFIG_DIR={directory}; "
        )
        if github:
            prefix += (
                "export GH_TOKEN=$XI_SHELL_KEY GH_PROMPT_DISABLED=1 "
                "GH_NO_UPDATE_NOTIFIER=1; "
            )
        return prefix

    return GuestBridge(
        env,
        handlers,
        route=_route,
        shell_env=shell_env,
        unix_listener="gh.sock" if github else None,
    )


@asynccontextmanager
async def open_guest_tools(
    env: Environment, handlers: dict[str, Handler]
) -> AsyncGenerator[GuestBridge]:
    result = await env.execute(["mkdir", "-p", BIN, "/workspace"])
    if result.exit_code:
        raise RuntimeError("Could not prepare guest tools.")
    if "xic" in handlers:
        with as_file(files("xi_core.infrastructure.xic").joinpath("xic.sh")) as script:
            await env.copy_from_host(script, BIN + "/xic")
        if (await env.execute(["chmod", "755", BIN + "/xic"])).exit_code:
            raise RuntimeError("Could not install xic.")
    bridge = guest_tools_bridge(env, handlers)
    async with bridge.open():
        if "api" in handlers:
            socket = bridge.directory + "/gh.sock"
            await env.write(
                bridge.directory + "/config.yml",
                f"http_unix_socket: {socket}\n".encode(),
            )
        yield bridge
