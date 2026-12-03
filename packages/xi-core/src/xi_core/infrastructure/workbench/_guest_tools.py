from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.resources import as_file, files

from aiohttp import web
from xi_github import GIT_SERVICE, GITHUB_API_SERVICE
from xi_sandbox.environment import Environment
from xi_sandbox.guest_bridge import GuestBridge, Handler

from .. import xic
from ._paths import GUEST_BIN_DIRECTORY, GUEST_EXECUTABLE_MODE, WORKSPACE_ROOT

BRIDGE_ROUTE_PREFIX = "/_xi/"
_GITHUB_SOCKET_NAME = "gh.sock"
_GITHUB_CONFIG_NAME = "config.yml"
_XIC_PATH = f"{GUEST_BIN_DIRECTORY}/{xic.XIC_SERVICE}"
_XIC_SCRIPT = "xic.sh"


def _route(request: web.Request) -> tuple[str, str, str]:
    path = request.raw_path
    if path.startswith(BRIDGE_ROUTE_PREFIX):
        key, _, target = path.removeprefix(BRIDGE_ROUTE_PREFIX).partition("/")
        if target == xic.XIC_SERVICE:
            service, path = xic.XIC_SERVICE, xic.XIC_REQUEST_PATH
            if (
                request.content_length is None
                or request.content_length > xic.MAX_XIC_REQUEST_BYTES
            ):
                raise web.HTTPRequestEntityTooLarge(
                    max_size=xic.MAX_XIC_REQUEST_BYTES,
                    actual_size=request.content_length or 0,
                )
        elif target.startswith(f"{GIT_SERVICE}/"):
            service, path = GIT_SERVICE, target.removeprefix(GIT_SERVICE)
        else:
            raise web.HTTPNotFound()
    else:
        service = GITHUB_API_SERVICE
        key = request.headers.get("Authorization", "").partition(" ")[2]
    return key, service, path


def guest_tools_bridge(env: Environment, handlers: dict[str, Handler]) -> GuestBridge:
    github = GITHUB_API_SERVICE in handlers

    def shell_env(port: int, directory: str, key: str) -> str:
        prefix = (
            f'export PATH={GUEST_BIN_DIRECTORY}:"$PATH" XI_SHELL_KEY={key} XI_GIT_PORT={port} '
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
        unix_listener=_GITHUB_SOCKET_NAME if github else None,
    )


@asynccontextmanager
async def open_guest_tools(
    env: Environment, handlers: dict[str, Handler]
) -> AsyncGenerator[GuestBridge]:
    result = await env.execute(["mkdir", "-p", GUEST_BIN_DIRECTORY, WORKSPACE_ROOT])
    if result.exit_code:
        raise RuntimeError("Could not prepare guest tools.")
    if xic.XIC_SERVICE in handlers:
        with as_file(files(xic).joinpath(_XIC_SCRIPT)) as script:
            await env.copy_from_host(script, _XIC_PATH)
        if (await env.execute(["chmod", GUEST_EXECUTABLE_MODE, _XIC_PATH])).exit_code:
            raise RuntimeError("Could not install xic.")
    bridge = guest_tools_bridge(env, handlers)
    async with bridge.open():
        if GITHUB_API_SERVICE in handlers:
            socket = f"{bridge.directory}/{_GITHUB_SOCKET_NAME}"
            await env.write(
                f"{bridge.directory}/{_GITHUB_CONFIG_NAME}",
                f"http_unix_socket: {socket}\n".encode(),
            )
        yield bridge
