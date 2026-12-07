import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from uuid import uuid4

from aiohttp import web

from .._environment import Environment
from .._diagnostics import error_trace
from ._protocol import Reply, Request
from ._transport import open_transport

Handler = Callable[[Request, bytes, str | None], Awaitable[Reply]]
Route = Callable[[web.Request], tuple[str, str, str]]
ShellEnvironment = Callable[[int, str, str], str]
_MAX_ACTIVE_REQUESTS_PER_SHELL = 16
_MAX_PATH_CHARS = 8192
_MAX_ERROR_BODY_CHARS = 2048
_MAX_ERROR_REASON_CHARS = 200
_GUEST_BRIDGE_DIRECTORY_PREFIX = "/tmp/xi-shell-"
_logger = logging.getLogger(__name__)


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
        async with open_transport(
            self._env, self._directory, self.dispatch, self._unix_listener
        ) as port:
            self._port = port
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
        except Exception as exc:
            _logger.warning(
                "bridge.request.failed service=%s error=%s", service, error_trace(exc)
            )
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
            if active:
                _logger.debug("bridge.requests.cancelling count=%d", len(active))
            for task in active:
                task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
            if active:
                _logger.debug("bridge.requests.cancelled count=%d", len(active))
