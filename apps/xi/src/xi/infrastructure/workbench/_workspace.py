import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import (
    AbstractAsyncContextManager,
    nullcontext,
    suppress,
)
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

from microsandbox import ExecTimeoutError
from xi_git import DiffStat as GitDiffStat
from xi_git import GitRepository, compare_trees, snapshot_worktree
from xi_sandbox import Environment, Shell

from ...application.exceptions import CommandTimeoutError
from ...application.workspace import (
    CommandOutput,
    CommittingWorkspace,
    OpenWorkspace,
    ReceiveCommandOutput,
    ReportCommandOutput,
    WorkspaceChanges,
    WorkspaceCommit,
)
from ...workspace import DiffStat
from . import _repository_files
from ._command_preview import command_preview
from ._git_execution import SandboxGitExecution
from ._paths import WORKSPACE_ROOT
from ._repositories import (
    PreparedRepository,
    push_bundle,
)

_WORKSPACE_COMMAND_TIMEOUT_SECONDS = 300
_SHELL_TIMEOUT_SECONDS = 600
_MAX_PUBLICATION_BUNDLE_BYTES = 64 * 1024 * 1024
_RUN_START_REF = "refs/xi/run-start"

PrepareCommand = Callable[[str | None, str], AbstractAsyncContextManager[str]]


def plain_command(
    repository: str | None, command: str
) -> AbstractAsyncContextManager[str]:
    return nullcontext(command)


async def run_guest_command(
    env: Environment, argv: Sequence[str], *, cwd: str | None = None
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
class GitWorkspace(OpenWorkspace, CommittingWorkspace, WorkspaceChanges):
    environment: Environment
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
    ) -> CommandOutput:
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
                self.environment,
                path,
                timeout=_SHELL_TIMEOUT_SECONDS,
                on_output=on_output,
            )
            result = await shell.execute(prepared)
        return CommandOutput(result.exit_code, result.stdout, result.stderr)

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

            try:
                return await self.environment.execute_stream(
                    ["sh", "-c", prepared],
                    cwd=path,
                    timeout=_SHELL_TIMEOUT_SECONDS,
                    on_output=receive,
                )
            except ExecTimeoutError as error:
                raise CommandTimeoutError("Command timed out.") from error

    async def list_files(
        self, repository: str, pattern: str, offset: int, limit: int
    ) -> str:
        return await _repository_files.list_files(
            self.environment,
            (await self.repository(repository)).guest_path,
            pattern,
            offset,
            limit,
        )

    async def project_instructions(self, repository: str, directory: str) -> str:
        return await _repository_files.project_instructions(
            self.environment, (await self.repository(repository)).guest_path, directory
        )

    async def read_file(
        self, repository: str, path: str, start_line: int, line_count: int
    ) -> str:
        root = (await self.repository(repository)).guest_path
        return await _repository_files.read_file(
            self.environment, root, path, start_line, line_count
        )

    async def search_files(
        self, repository: str, query: str, path: str, regex: bool, max_matches: int
    ) -> str:
        root = (await self.repository(repository)).guest_path
        return await _repository_files.search_files(
            self.environment, root, query, path, regex, max_matches
        )

    async def apply_patch(self, repository: str, patch: str) -> str:
        root = (await self.repository(repository)).guest_path
        async with self._writes:
            return await _repository_files.apply_patch(self.environment, root, patch)

    async def commit_changes(self, repository: str, message: str) -> WorkspaceCommit:
        repo = await self.repository(repository)
        async with self._writes:
            return WorkspaceCommit(repo.source.slug, await self._commit(repo, message))

    async def _commit(self, repo: PreparedRepository, message: str) -> str:
        if not message.strip():
            raise ValueError("Enter a commit message.")
        current = await run_guest_command(
            self.environment,
            ("git", "symbolic-ref", "--short", "HEAD"),
            cwd=repo.guest_path,
        )
        if current != repo.branch:
            raise ValueError(f"Switch to the session branch {repo.branch} first.")
        await run_guest_command(
            self.environment, ("git", "add", "-A"), cwd=repo.guest_path
        )
        if await run_guest_command(
            self.environment,
            ("git", "diff", "--cached", "--name-only"),
            cwd=repo.guest_path,
        ):
            await run_guest_command(
                self.environment,
                (
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgSign=false",
                    "commit",
                    "-m",
                    message,
                ),
                cwd=repo.guest_path,
            )
        return await run_guest_command(
            self.environment, ("git", "rev-parse", "HEAD"), cwd=repo.guest_path
        )

    async def publishable_commit(self, repo: PreparedRepository) -> str:
        ref = f"refs/heads/{repo.branch}"
        head = await run_guest_command(
            self.environment,
            ("git", "rev-parse", f"{ref}^{{commit}}"),
            cwd=repo.guest_path,
        )
        if head == repo.base:
            raise ValueError("Commit changes before pushing.")
        return head

    async def push(self, repo: PreparedRepository, *, expected_commit: str) -> str:
        ref = f"refs/heads/{repo.branch}"
        guest_bundle = f"/tmp/xi-publish-{uuid4().hex}.bundle"
        if await self.publishable_commit(repo) != expected_commit:
            raise ValueError("The branch changed after publication was requested.")
        await run_guest_command(
            self.environment,
            ("git", "bundle", "create", guest_bundle, f"{repo.base}..{ref}"),
            cwd=repo.guest_path,
        )
        try:
            with TemporaryDirectory(prefix="xi-publish-") as directory:
                bundle = Path(directory) / "changes.bundle"
                await self.environment.download(
                    guest_bundle, bundle, max_bytes=_MAX_PUBLICATION_BUNDLE_BYTES
                )
                return await push_bundle(repo, bundle, expected_head=expected_commit)
        finally:
            with suppress(Exception):
                await run_guest_command(
                    self.environment, ("rm", "-f", "--", guest_bundle)
                )

    @property
    def baselines(self) -> dict[str, str]:
        return {slug: repo.base for slug, repo in self.repositories.items()}

    async def snapshot(self, repository: str, *, run_start: bool) -> str:
        repo = await self.repository(repository)
        return await snapshot_worktree(
            SandboxGitExecution(self.environment),
            GitRepository(repo.guest_path),
            pin_ref=_RUN_START_REF if run_start else None,
        )

    async def diff(self, repository: str, before: str, after: str) -> str | DiffStat:
        repo = await self.repository(repository)
        diff = await compare_trees(
            SandboxGitExecution(self.environment),
            GitRepository(repo.guest_path),
            before,
            after,
        )
        return DiffStat(diff.text) if isinstance(diff, GitDiffStat) else diff
