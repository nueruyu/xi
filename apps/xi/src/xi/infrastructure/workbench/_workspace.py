import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Literal

from xi_git import DiffStat, GitRepository, compare_trees, snapshot_worktree
from xi_sandbox import Sandbox, Shell, ShellResult

from ...application.workspace import ReceiveCommandOutput, ReportCommandOutput
from . import _repository_files
from ._command_preview import command_preview
from ._git_execution import SandboxGitExecution
from ._paths import WORKSPACE_ROOT
from ._repositories import PreparedRepository

_WORKSPACE_COMMAND_TIMEOUT_SECONDS = 300
_SHELL_TIMEOUT_SECONDS = 600
_RUN_START_REF = "refs/xi/run-start"

PrepareCommand = Callable[[str | None, str], AbstractAsyncContextManager[str]]


def plain_command(
    repository: str | None, command: str
) -> AbstractAsyncContextManager[str]:
    return nullcontext(command)


async def run_guest_command(
    env: Sandbox, argv: Sequence[str], *, cwd: str | None = None
) -> str:
    result = await env.execute(
        argv, cwd=cwd, timeout=_WORKSPACE_COMMAND_TIMEOUT_SECONDS
    )
    if result.exit_code:
        raise RuntimeError(
            result.stderr.decode("utf-8", errors="replace").strip()
            or f"{argv[0]} failed."
        )
    return result.stdout.decode("utf-8", errors="replace").strip()


@dataclass(frozen=True, slots=True)
class GitWorkspace:
    sandbox: Sandbox
    repositories: dict[str, PreparedRepository]

    shell_command: PrepareCommand = plain_command

    prepare_repository: Callable[[str], Awaitable[PreparedRepository | None]] | None = (
        None
    )

    _writes: asyncio.Lock = field(
        default_factory=asyncio.Lock, init=False, repr=False, compare=False
    )

    async def repository(self, slug: str) -> PreparedRepository:
        slug = slug.lower()
        if slug in self.repositories:
            return self.repositories[slug]
        if self.prepare_repository is None:
            raise ValueError("Select a repository registered for this session.")
        # A first read can install a checkout. Ready repositories skip this lock.
        async with self._writes:
            if slug in self.repositories:
                return self.repositories[slug]
            repo = await self.prepare_repository(slug)
            if repo is None:
                raise ValueError("Read access was denied for this repository.")
            return repo

    async def execute_command(
        self,
        command: str,
        repository: str | None,
        *,
        report_output: ReportCommandOutput | None = None,
    ) -> ShellResult:
        path = (
            WORKSPACE_ROOT
            if repository is None
            else (await self.repository(repository)).guest_path
        )
        slug = repository.lower() if repository else None
        async with (
            self.shell_command(slug, command) as prepared,
            command_preview(report_output) as on_output,
        ):
            shell = Shell(
                self.sandbox,
                path,
                timeout=_SHELL_TIMEOUT_SECONDS,
                on_output=on_output,
            )
            return await shell.execute(prepared)

    async def stream_command(
        self,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput,
        report_output: ReportCommandOutput | None = None,
    ) -> int:
        path = (
            WORKSPACE_ROOT
            if repository is None
            else (await self.repository(repository)).guest_path
        )
        slug = repository.lower() if repository else None
        async with (
            self.shell_command(slug, command) as prepared,
            command_preview(report_output) as preview,
        ):

            async def receive(name: Literal["stdout", "stderr"], data: bytes) -> None:
                if preview is not None:
                    preview(name, data)
                await receive_output(name, data)

            return await self.sandbox.execute_stream(
                ["sh", "-c", prepared],
                cwd=path,
                timeout=_SHELL_TIMEOUT_SECONDS,
                on_output=receive,
            )

    async def list_files(
        self, repository: str, pattern: str, offset: int, limit: int
    ) -> str:
        return await _repository_files.list_files(
            self.sandbox,
            (await self.repository(repository)).guest_path,
            pattern,
            offset,
            limit,
        )

    async def project_instructions(self, repository: str, directory: str) -> str:
        return await _repository_files.project_instructions(
            self.sandbox, (await self.repository(repository)).guest_path, directory
        )

    async def read_file(
        self, repository: str, path: str, start_line: int, line_count: int
    ) -> str:
        root = (await self.repository(repository)).guest_path
        return await _repository_files.read_file(
            self.sandbox, root, path, start_line, line_count
        )

    async def search_files(
        self, repository: str, query: str, path: str, regex: bool, max_matches: int
    ) -> str:
        root = (await self.repository(repository)).guest_path
        return await _repository_files.search_files(
            self.sandbox, root, query, path, regex, max_matches
        )

    async def apply_patch(self, repository: str, patch: str) -> str:
        root = (await self.repository(repository)).guest_path
        async with self._writes:
            return await _repository_files.apply_patch(self.sandbox, root, patch)

    @property
    def baselines(self) -> dict[str, str]:
        return {slug: repo.base for slug, repo in self.repositories.items()}

    async def snapshot(self, repository: str, *, run_start: bool) -> str:
        repo = await self.repository(repository)
        return await snapshot_worktree(
            SandboxGitExecution(self.sandbox),
            GitRepository(repo.guest_path),
            pin_ref=_RUN_START_REF if run_start else None,
        )

    async def diff(self, repository: str, before: str, after: str) -> str | DiffStat:
        repo = await self.repository(repository)
        return await compare_trees(
            SandboxGitExecution(self.sandbox),
            GitRepository(repo.guest_path),
            before,
            after,
        )
