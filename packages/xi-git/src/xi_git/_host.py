import asyncio
import logging
import os
import re
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from .exceptions import GitCommandError

_log = logging.getLogger(__name__)
_HOST_COMMAND_TIMEOUT_SECONDS = 300
_DIAGNOSTIC_LIMIT = 16 * 1024
_HTTP_ERROR = re.compile(r"the requested url returned error: ([45][0-9]{2})\b")
_STDERR_REASONS = (
    (
        "repository lacks these prerequisite commits",
        "Bundle prerequisites are missing.",
    ),
    ("authentication failed", "The remote rejected Git authentication."),
    ("repository not found", "The remote repository is missing or inaccessible."),
    ("protected branch update failed", "The remote branch is protected."),
    (
        "repository rule violations found",
        "The update violates remote repository rules.",
    ),
    ("could not resolve host", "Git could not resolve the remote host."),
    ("failed to connect", "Git could not connect to the remote host."),
)


def _git_reason(stdout: bytes, stderr: bytes) -> str:
    # Only emit fixed messages and numeric HTTP status. Output can contain secrets.
    error = stderr[-_DIAGNOSTIC_LIMIT:].decode(errors="replace").lower()
    for marker, reason in _STDERR_REASONS:
        if marker in error:
            return reason
    if match := _HTTP_ERROR.search(error):
        return f"The remote returned HTTP {match[1]}."
    for line in stdout[-_DIAGNOSTIC_LIMIT:].decode(errors="replace").splitlines():
        fields = line.split("\t", 2)
        if len(fields) != 3 or fields[0] != "!":
            continue
        status = fields[2]
        if status in {"[rejected] (fetch first)", "[rejected] (non-fast-forward)"}:
            return "Updating the remote branch would not be a fast-forward."
        if status == "[remote rejected] (protected branch hook declined)":
            return "The remote branch is protected."
        if status.startswith("[remote rejected]"):
            return "The remote rejected the branch update."
        if status.startswith("[remote failure]"):
            return "The remote did not confirm the branch update."
    return "Git did not report a recognized reason."


def _git_failure(
    operation: str, reason: str, *, exit_code: int | None = None
) -> GitCommandError:
    error = GitCommandError(operation, reason, exit_code=exit_code)
    _log.warning("%s", error)
    return error


async def _host_command(
    *argv: str,
    cwd: Path | None = None,
    timeout: float = _HOST_COMMAND_TIMEOUT_SECONDS,
    extra_env: Mapping[str, str] | None = None,
    git_operation: str | None = None,
) -> str:
    env = {
        **os.environ,
        **(extra_env or {}),
    }
    if git_operation is not None:
        env["LC_ALL"] = "C"
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError:
        if git_operation is not None:
            raise _git_failure(git_operation, "Git could not be started.") from None
        raise
    try:
        async with asyncio.timeout(timeout):
            stdout, stderr = await process.communicate()
    except BaseException as error:
        with suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        if git_operation is not None and isinstance(error, TimeoutError):
            raise _git_failure(git_operation, "Git timed out.") from None
        raise
    if process.returncode:
        if git_operation is not None:
            raise _git_failure(
                git_operation, _git_reason(stdout, stderr), exit_code=process.returncode
            )
        # Host command diagnostics can contain credential-helper output.
        raise RuntimeError(
            f"{argv[0]} failed (exit {process.returncode}). Check host authentication and repository access."
        )
    return stdout.decode("utf-8", errors="replace").strip()


async def run_host_git(
    *args: str,
    cwd: Path | None = None,
    extra_env: Mapping[str, str] | None = None,
    operation: str | None = None,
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
        git_operation=operation,
    )
