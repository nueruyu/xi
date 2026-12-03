import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from uuid import uuid4

from aiohttp import web

from .._defaults import BRIDGE_VSOCK_PORT
from .._environment import Environment
from ._protocol import MAX_BODY, Reply, Request
from ._socat import socat_command

Handler = Callable[[Request, bytes, str | None], Awaitable[Reply]]
Route = Callable[[web.Request], tuple[str, str, str]]
ShellEnvironment = Callable[[int, str, str], str]
_VSOCK_HOST_CID = 2
_LISTENER_STARTUP_TIMEOUT_SECONDS = 10
_MAX_ACTIVE_REQUESTS_PER_SHELL = 16
_MAX_PATH_CHARS = 8192
_MAX_ERROR_BODY_CHARS = 2048
_MAX_ERROR_REASON_CHARS = 200
_GUEST_BRIDGE_DIRECTORY_PREFIX = "/tmp/xi-shell-"

# Match the listener to its process, including when another guest service
# already owns a loopback port. Linux publishes the port in hexadecimal.
_LISTENER_PORT = r"""
while :; do
    if read -r pid < "$1" 2>/dev/null; then
        test -d "/proc/$pid" || exit 1
        for fd in /proc/"$pid"/fd/*; do
            link=$(readlink "$fd") || continue
            case "$link" in socket:\[*\]) ;; *) continue;; esac
            inode=${link#*\[}; inode=${inode%\]}
            port=$(awk -v i="$inode" '$4 == "0A" && $10 == i { print substr($2, 10) }' /proc/net/tcp)
            if [ -n "$port" ]; then printf '%s' "$port"; exit; fi
        done
    fi
    sleep 0.05
done
"""


@dataclass
class _Shell:
    context: str | None
    active: set[asyncio.Task[object]] = field(default_factory=set[asyncio.Task[object]])


class GuestBridge:
    def __init__(
        self,
        env: Environment,
        handlers: dict[str, Handler],
        *,
        route: Route,
        shell_env: ShellEnvironment,
        unix_listener: str | None = None,
    ) -> None:
        self._env = env
        self._handlers = handlers
        self._route = route
        self._shell_env = shell_env
        self._unix_listener = unix_listener
        self._shells: dict[str, _Shell] = {}
        self._port = 0
        self._directory = _GUEST_BRIDGE_DIRECTORY_PREFIX + uuid4().hex

    @property
    def directory(self) -> str:
        return self._directory

    @asynccontextmanager
    async def open(self) -> AsyncGenerator[None]:
        env = self._env
        if env.bridge_socket is None:
            raise RuntimeError("Guest bridge requires a registered vsock endpoint.")
        async with AsyncExitStack() as stack:
            directory = self._directory
            result = await env.execute(["mkdir", "-p", directory])
            if result.exit_code:
                raise RuntimeError("Could not prepare guest tools.")
            stack.push_async_callback(env.execute, ["rm", "-rf", "--", directory])
            socat = await socat_command(env)
            app = web.Application(client_max_size=MAX_BODY + 1)
            app.router.add_route("*", "/{path:.*}", self.dispatch)
            runner = web.AppRunner(
                app, handler_cancellation=True, auto_decompress=False, access_log=None
            )
            await runner.setup()
            stack.push_async_callback(runner.cleanup)
            await web.UnixSite(runner, str(env.bridge_socket)).start()
            pid_file = directory + "/listener.pid"
            upstream = f"VSOCK-CONNECT:{_VSOCK_HOST_CID}:{BRIDGE_VSOCK_PORT}"
            await stack.enter_async_context(
                env.open_process(
                    [
                        "sh",
                        "-c",
                        'echo $$ > "$1"; shift; exec "$@"',
                        "sh",
                        pid_file,
                        *socat,
                        "TCP4-LISTEN:0,bind=127.0.0.1,fork",
                        upstream,
                    ]
                )
            )
            ready = await env.execute(
                ["sh", "-c", _LISTENER_PORT, "sh", pid_file],
                timeout=_LISTENER_STARTUP_TIMEOUT_SECONDS,
            )
            if ready.exit_code:
                raise RuntimeError("Guest relay failed to start.")
            self._port = int(ready.stdout.strip(), 16)
            if self._unix_listener is not None:
                socket = f"{directory}/{self._unix_listener}"
                await stack.enter_async_context(
                    env.open_process(
                        [*socat, f"UNIX-LISTEN:{socket},mode=0600,fork", upstream]
                    )
                )
                await env.execute(
                    [
                        "sh",
                        "-ec",
                        'until test -S "$1"; do sleep 0.05; done',
                        "sh",
                        socket,
                    ],
                    timeout=_LISTENER_STARTUP_TIMEOUT_SECONDS,
                )
            yield

    async def dispatch(self, request: web.Request) -> web.Response:
        try:
            key, service, path = self._route(request)
        except web.HTTPException as error:
            return web.Response(status=error.status)
        handler = self._handlers.get(service)
        shell = self._shells.get(key)
        if shell is None or handler is None:
            return web.Response(status=HTTPStatus.FORBIDDEN)
        if len(shell.active) >= _MAX_ACTIVE_REQUESTS_PER_SHELL:
            return web.Response(status=HTTPStatus.TOO_MANY_REQUESTS)
        task = asyncio.current_task()
        assert task is not None
        shell.active.add(task)
        try:
            if len(path) > _MAX_PATH_CHARS:
                raise ValueError("Guest bridge request path is too long.")
            req = Request(
                service=service,
                method=request.method,
                path=path,
                headers={
                    name.lower(): request.headers[name]
                    for name in request.headers
                    if name.lower() != "authorization"
                },
            )
            data = await request.read()
            reply = await handler(req, data, shell.context)
            return web.Response(
                status=reply.status,
                body=reply.data,
                headers={"Content-Type": reply.content_type},
                reason=reply.reason,
            )
        except (ValueError, PermissionError) as error:
            message = str(error)[:_MAX_ERROR_BODY_CHARS]
            # BusyBox wget includes the reason phrase in its error output.
            reason = "".join(
                c if " " <= c <= "~" else " " for c in message[:_MAX_ERROR_REASON_CHARS]
            )
            return web.Response(
                status=HTTPStatus.FORBIDDEN, text=message + "\n", reason=reason
            )
        except web.HTTPException:
            raise
        except Exception:
            return web.Response(
                status=HTTPStatus.BAD_GATEWAY, text="Host operation failed.\n"
            )
        finally:
            shell.active.discard(task)

    @asynccontextmanager
    async def command(self, context: str | None, command: str) -> AsyncGenerator[str]:
        key = uuid4().hex
        shell = self._shells[key] = _Shell(context)
        try:
            yield self._shell_env(self._port, self._directory, key) + command
        finally:
            del self._shells[key]
            active = list(shell.active)
            for task in active:
                task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
