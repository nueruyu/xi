import asyncio
import os
from contextlib import suppress
from pathlib import Path


async def host_command(
    *argv: str, cwd: Path | None = None, timeout: float = 300
) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}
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


async def git_host(*args: str, cwd: Path | None = None) -> str:
    return await host_command(
        "git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "fetch.fsckObjects=true",
        "-c",
        "submodule.recurse=false",
        *args,
        cwd=cwd,
    )
