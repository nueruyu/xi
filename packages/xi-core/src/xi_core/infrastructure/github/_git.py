import asyncio
import base64
import os
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path


async def host_command(
    *argv: str,
    cwd: Path | None = None,
    timeout: float = 300,
    extra_env: Mapping[str, str] | None = None,
) -> str:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GH_PROMPT_DISABLED": "1",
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


async def git_host(
    *args: str, cwd: Path | None = None, extra_env: Mapping[str, str] | None = None
) -> str:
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
        extra_env=extra_env,
    )


def git_credentials(url: str, token: str) -> dict[str, str]:
    header = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_COUNT": "3",
        "GIT_CONFIG_KEY_0": "credential.helper",
        "GIT_CONFIG_VALUE_0": "",
        "GIT_CONFIG_KEY_1": "http.followRedirects",
        "GIT_CONFIG_VALUE_1": "false",
        "GIT_CONFIG_KEY_2": f"http.{url}.extraHeader",
        "GIT_CONFIG_VALUE_2": "Authorization: Basic " + header,
    }
