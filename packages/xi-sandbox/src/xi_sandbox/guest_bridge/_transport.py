from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager

from aiohttp import web

from .._defaults import BRIDGE_VSOCK_PORT
from .._environment import Environment
from ._protocol import MAX_BODY
from ._socat import socat_command

_VSOCK_HOST_CID = 2
_LISTENER_STARTUP_TIMEOUT_SECONDS = 10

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



@asynccontextmanager
async def open_transport(
    env: Environment,
    directory: str,
    dispatch: Callable[[web.Request], Awaitable[web.Response]],
    unix_listener: str | None,
) -> AsyncGenerator[int]:
    if env.bridge_socket is None:
        raise RuntimeError("Guest bridge requires a registered vsock endpoint.")
    async with AsyncExitStack() as stack:
        result = await env.execute(["mkdir", "-p", directory])
        if result.exit_code:
            raise RuntimeError("Could not prepare guest tools.")
        stack.push_async_callback(env.execute, ["rm", "-rf", "--", directory])
        socat = await socat_command(env)
        app = web.Application(client_max_size=MAX_BODY + 1)
        app.router.add_route("*", "/{path:.*}", dispatch)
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
        port = int(ready.stdout.strip(), 16)
        if unix_listener is not None:
            socket = f"{directory}/{unix_listener}"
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
        yield port
