import asyncio
import os
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

_HOST_COMMAND_TIMEOUT_SECONDS = 300


async def _host_command(
    *argv: str,
    cwd: Path | None = None,
    timeout: float = _HOST_COMMAND_TIMEOUT_SECONDS,
    extra_env: Mapping[str, str] | None = None,
) -> str:
    env = {
        **os.environ,
        **(extra_env or {}),
    }
    process = await asyncio.create_subprocess_exec(
        *argv,
        cwd=cwd,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(timeout):
            stdout, _ = await process.communicate()
    except BaseException:
        with suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        # Host command diagnostics can contain credential-helper output.
        raise RuntimeError(
            f"{argv[0]} failed (exit {process.returncode}). Check host authentication and repository access."
        )
    return stdout.decode("utf-8", errors="replace").strip()


async def run_host_git(
    *args: str, cwd: Path | None = None, extra_env: Mapping[str, str] | None = None
) -> str:
    return await _host_command(
        "git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "fetch.fsckObjects=true",
        "-c",
        "submodule.recurse=false",
        *args,
        cwd=cwd,
        extra_env={"GIT_TERMINAL_PROMPT": "0", **(extra_env or {})},
    )
