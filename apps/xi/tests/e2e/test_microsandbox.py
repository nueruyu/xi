import asyncio
import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from microsandbox import Sandbox, SandboxNotFoundError
from persistent_storage import StorageLimits
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.environment_config import DEFAULT_IMAGE
from xi.domain.session import Session, SessionId
from xi.domain.tool_execution import ToolExecutionId
from xi.infrastructure.python_tools import package_trust_environment
from xi.infrastructure.tool_output import FileToolOutputStore
from xi.infrastructure.workbench import (
    GitWorkspace,
    MicrosandboxWorkspaces,
    SandboxGitExecution,
    WorkbenchSetup,
    WorkspaceRepositoryOperations,
)
from xi.infrastructure.workbench._guest_tools import open_guest_tools
from xi.infrastructure.workbench._repositories import PreparedRepository
from xi_git import collect_diff, prepare_repository
from xi_sandbox import SandboxConfig, SandboxManager, Shell
from xi_sandbox import _sandbox_manager as module
from xi_sandbox.exceptions import CommandTimeoutError, SandboxOperationError

pytestmark = pytest.mark.sandbox_e2e
_BROKEN = "def add(a, b):\n    return a - b\n"
_FIXED = "def add(a, b):\n    return a + b\n"


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        [
            "git",
            "--no-optional-locks",
            "-c",
            "user.name=xi-test",
            "-c",
            "user.email=xi@test.invalid",
            "-c",
            "commit.gpgsign=false",
            "-C",
            str(repo),
            *args,
        ],
        check=True,
        capture_output=True,
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    system, machine = (platform.system(), platform.machine())
    if system == "Linux":
        if not os.access("/dev/kvm", os.R_OK | os.W_OK):
            pytest.fail(
                "Sandbox E2E requires accessible /dev/kvm on Linux. Run on a Linux/KVM host; ordinary pytest needs no virtualization."
            )
    elif (system, machine) != ("Darwin", "arm64"):
        pytest.fail(
            "Sandbox E2E supports Linux/KVM or macOS Apple Silicon; Windows preview is not verified by xi."
        )
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "calculator.py").write_text(_BROKEN)
    (repo / "obsolete.py").write_text("LEGACY = True\n")
    (repo / ".gitattributes").write_text(
        "tests/ export-ignore\nmetadata.txt export-subst\n"
    )
    (repo / "metadata.txt").write_text("$Format:%H$\n")
    (repo / "calculator-link").symlink_to("calculator.py")
    (repo / "check.sh").write_text("#!/bin/sh\nexit 0\n")
    (repo / "check.sh").chmod(0o755)
    (repo / ".gitignore").write_text("__pycache__/\n*.pyc\nobsolete.py\n")
    (repo / "tests/test_calculator.py").write_text(
        "import unittest\nfrom calculator import add\n\nclass CalculatorTest(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"
    )
    git(repo, "init")
    git(repo, "add", ".")
    git(repo, "add", "--force", "obsolete.py")
    git(repo, "commit", "-m", "baseline")
    return repo


def assert_host_unchanged(repo: Path, index: bytes, head: bytes) -> None:
    assert (repo / "calculator.py").read_text() == _BROKEN
    assert (repo / "obsolete.py").read_text() == "LEGACY = True\n"
    assert not (repo / "new.py").exists()
    assert (repo / ".git/index").read_bytes() == index
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == b""
    assert git(repo, "rev-parse", "HEAD") == head


async def test_vm_edit_test_diff_and_isolation(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = uuid4()
    monkeypatch.setattr(module, "uuid4", lambda: token)
    index = (repo / ".git/index").read_bytes()
    head = git(repo, "rev-parse", "HEAD")
    async with SandboxManager.temporary(SandboxConfig("python:3.11")) as sandbox:
        repository, base_commit = await prepare_repository(
            SandboxGitExecution(sandbox), repo
        )
        workspace = repository.path
        shell = Shell(sandbox, workspace)
        assert (await sandbox.read(f"{workspace}/calculator.py")).decode() == _BROKEN
        assert await sandbox.read(f"{workspace}/metadata.txt") == b"$Format:%H$\n"
        metadata = await sandbox.execute(
            [
                "python3",
                "-c",
                "import os, stat; assert os.readlink('calculator-link') == 'calculator.py'; assert stat.S_IMODE(os.stat('check.sh').st_mode) == 0o755; assert os.path.isfile('tests/test_calculator.py')",
            ],
            cwd=workspace,
        )
        assert metadata.exit_code == 0, metadata.stderr
        tools = await sandbox.execute(
            [
                "sh",
                "-c",
                "command -v python3 && command -v git && command -v tar && command -v sh",
            ],
            cwd=workspace,
        )
        assert tools.exit_code == 0, tools.stderr
        command = "python3 -B -m unittest discover -s tests -v"
        broken = await shell.execute(command)
        assert broken.exit_code != 0
        assert "FAIL: test_add" in broken.stderr
        edit = await shell.execute(
            shlex.join(
                [
                    "python3",
                    "-c",
                    f"from pathlib import Path; Path('calculator.py').write_bytes({_FIXED.encode()!r})",
                ]
            )
        )
        assert edit.exit_code == 0, edit.stderr
        fixed = await shell.execute(command)
        assert fixed.exit_code == 0, fixed.stderr
        assert "Ran 1 test" in fixed.stderr
        await sandbox.write(f"{workspace}/new.py", b"NEW = True\n")
        assert (
            await sandbox.execute(["rm", "obsolete.py"], cwd=workspace)
        ).exit_code == 0
        guest_index = await sandbox.read(f"{workspace}/.git/index")
        patch = await collect_diff(
            SandboxGitExecution(sandbox), repository, base_commit=base_commit
        )
        assert await sandbox.read(f"{workspace}/.git/index") == guest_index
        assert b"diff --git a/calculator.py b/calculator.py" in patch
        assert b"new file mode" in patch and b"b/new.py" in patch
        assert b"deleted file mode" in patch and b"a/obsolete.py" in patch
        assert b"+    return a + b" in patch
        committed = await shell.execute("git add -A && git commit -m 'task result'")
        assert committed.exit_code == 0, committed.stderr
        assert (
            await collect_diff(
                SandboxGitExecution(sandbox), repository, base_commit=base_commit
            )
            == patch
        )
        assert_host_unchanged(repo, index, head)
        with pytest.raises(
            SandboxOperationError, match="command output exceeds 1048576"
        ):
            await sandbox.execute(
                [
                    "python3",
                    "-c",
                    "import sys; sys.stdout.write('x' * (2 * 1024 * 1024))",
                ],
                cwd=workspace,
            )
        assert (
            await sandbox.execute(
                ["python3", "-c", "print('still alive')"], cwd=workspace
            )
        ).stdout.strip() == b"still alive"
        session_id = SessionId("test")
        execution_id = ToolExecutionId("large-output")
        store = FileToolOutputStore(
            repo.parent / "outputs", StorageLimits(4 << 20, 8 << 20, 8 << 20, 0, 10)
        )
        async with store.capture(session_id, execution_id) as capture:
            exit_code = await sandbox.execute_stream(
                [
                    "python3",
                    "-c",
                    "import sys; sys.stdout.write('x' * (2 * 1024 * 1024)); sys.stderr.write('done')",
                ],
                cwd=workspace,
                on_output=capture.receive,
            )
            summary = capture.summary()
        assert exit_code == 0
        assert summary.status == "complete"
        assert summary.stdout_saved_bytes == 2 * 1024 * 1024
        assert summary.stderr_saved_bytes == 4
        stderr = await store.read(session_id, execution_id, "stderr", 0, 4)
        assert stderr.data == b"done"
        page = await store.read(session_id, execution_id, "stdout", 1024 * 1024, 16)
        assert page.data == b"x" * 16
        created = await sandbox.execute(
            [
                "python3",
                "-c",
                "from pathlib import Path; Path('large.txt').write_bytes(b'x' * (1024 * 1024 + 1))",
            ],
            cwd=workspace,
        )
        assert created.exit_code == 0
        with pytest.raises(SandboxOperationError, match="configured read limit"):
            await sandbox.read(f"{workspace}/large.txt")
        assert (await sandbox.read(f"{workspace}/calculator.py")).decode() == _FIXED
        network = await sandbox.execute(
            [
                "python3",
                "-c",
                "import socket\ntry:\n    s = socket.create_connection(('1.1.1.1', 443), timeout=2)\nexcept OSError:\n    print('connection denied')\nelse:\n    s.close()\n    raise SystemExit('unexpected network access')\n",
            ],
            timeout=5,
            cwd=workspace,
        )
        assert network.exit_code == 0 and b"connection denied" in network.stdout
        secrets = await sandbox.execute(
            [
                "python3",
                "-c",
                "import os; assert not any(k in os.environ for k in ('OPENAI_API_KEY', 'GH_TOKEN', 'GITHUB_TOKEN', 'SSH_AUTH_SOCK'))",
            ],
            cwd=workspace,
        )
        assert secrets.exit_code == 0
        with pytest.raises(CommandTimeoutError, match="guest command exceeded"):
            await asyncio.wait_for(
                sandbox.execute(
                    ["python3", "-c", "import time; time.sleep(30)"],
                    timeout=1.0,
                    cwd=workspace,
                ),
                timeout=10,
            )
    assert_host_unchanged(repo, index, head)
    with pytest.raises(SandboxNotFoundError):
        await Sandbox.get(f"xi-{token.hex}")


async def test_vm_cleanup_after_body_exception(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = uuid4()
    monkeypatch.setattr(module, "uuid4", lambda: token)
    index = (repo / ".git/index").read_bytes()
    head = git(repo, "rev-parse", "HEAD")
    with pytest.raises(RuntimeError, match="deliberate body failure"):
        async with SandboxManager.temporary(SandboxConfig("python:3.11")) as sandbox:
            await prepare_repository(SandboxGitExecution(sandbox), repo)
            raise RuntimeError("deliberate body failure")
    with pytest.raises(SandboxNotFoundError):
        await Sandbox.get(f"xi-{token.hex}")
    assert_host_unchanged(repo, index, head)


@pytest.mark.parametrize(
    "install_commands",
    [
        ("python3 -m pip install --disable-pip-version-check --user uv",),
        ("python3 -m pip install pip==24.0", "python3 -m pip install uv"),
    ],
    ids=["user-install", "pip-24.0"],
)
async def test_guest_installs_uv_and_runs_pytest_from_pypi(
    repo: Path, tmp_path: Path, install_commands: tuple[str, ...]
) -> None:
    source = RepositorySource("example/python-tools")
    session = Session(
        SessionId(uuid4().hex),
        EnvironmentId("python-tools"),
        EnvironmentSpec(
            "Python tools",
            "python:3.11",
            (source,),
            '[network.allowed_https_hosts]\ninherit=false\nadd=["pypi.org", "files.pythonhosted.org"]',
        ),
        "Install Python tools",
        "2026-01-01T00:00:00Z",
    )
    (repo / "calculator.py").write_text(_FIXED)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "calculator"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n'
        '[dependency-groups]\ndev = ["pytest"]\n'
    )
    git(repo, "add", "calculator.py", "pyproject.toml")
    git(repo, "commit", "-m", "Prepare Python test project")

    root = tmp_path / "sessions"
    origin = root / session.id.value / "repositories" / source.slug / "origin.git"
    origin.parent.mkdir(parents=True)
    git(repo, "clone", "--bare", str(repo), str(origin))
    workspaces = MicrosandboxWorkspaces(
        root,
        WorkbenchSetup(author_name="xi Test", author_email="xi@example.test").open,
        https_environment=package_trust_environment,
    )
    try:
        async with workspaces.open(session) as workspace:
            for command in (
                *install_commands,
                "python3 -m uv lock",
                "python3 -m uv sync --dev --locked",
            ):
                result = await workspace.execute_command(command, source.slug)
                assert result.exit_code == 0, (command, result.stdout, result.stderr)
            tests = await workspace.execute_command(
                "python3 -m uv run --locked python -m pytest -q", source.slug
            )
            assert tests.exit_code == 0, (tests.stdout, tests.stderr)
            assert "1 passed" in tests.stdout
    finally:
        await workspaces.delete(session.id)


async def test_session_network_edits_preserve_disk_and_apply_to_guest(
    repo: Path, tmp_path: Path
) -> None:
    source = RepositorySource("example/network")
    session = Session(
        SessionId(uuid4().hex),
        EnvironmentId("test"),
        EnvironmentSpec("Test", DEFAULT_IMAGE, (source,)),
        "Network edits",
        "",
    )
    root = tmp_path / "sessions"
    origin = root / session.id.value / "repositories" / source.slug / "origin.git"
    origin.parent.mkdir(parents=True)
    git(repo, "clone", "--bare", str(repo), str(origin))
    workspaces = MicrosandboxWorkspaces(
        root,
        WorkbenchSetup(author_name="xi", author_email="xi@example.test").open,
        https_environment=package_trust_environment,
    )
    npm = "npm ping --registry=https://registry.npmjs.org --fetch-retries=0 --fetch-timeout=8000"
    offline = session.with_policy("[network.allowed_https_hosts]\ninherit=false")
    try:
        async with workspaces.open(session) as workspace:
            for command in (
                "python3 -m pip index versions pip --disable-pip-version-check",
                npm,
                "echo first > calculator.py && git add calculator.py && echo second >> calculator.py && echo untracked > new.txt && echo outside > /opt/xi-network-marker",
            ):
                result = await workspace.execute_command(command, source.slug)
                assert result.exit_code == 0, (command, result.stderr)
        async with workspaces.open(offline) as workspace:
            result = await workspace.execute_command(npm, source.slug)
            assert result.exit_code != 0
            result = await workspace.execute_command(
                "git show :calculator.py && cat calculator.py new.txt /opt/xi-network-marker",
                source.slug,
            )
            assert result.stdout.splitlines() == [
                "first",
                "first",
                "second",
                "untracked",
                "outside",
            ]
        async with workspaces.open(session) as workspace:
            result = await workspace.execute_command(npm, source.slug)
            assert result.exit_code == 0, result.stderr
    finally:
        await workspaces.delete(session.id)


async def test_stalled_shell_reports_its_last_output() -> None:
    async with SandboxManager.temporary(SandboxConfig("python:3.11")) as sandbox:
        shell = Shell(sandbox, "/tmp", timeout=2)
        async with asyncio.timeout(12):
            with pytest.raises(
                CommandTimeoutError, match="stderr: waiting for response"
            ):
                await shell.execute("echo 'waiting for response' >&2; exec sleep 120")
            assert (await shell.execute("echo ready")).stdout.strip() == "ready"


async def test_guest_process_can_be_read_to_its_natural_exit() -> None:
    async with SandboxManager.temporary(SandboxConfig("python:3.11")) as sandbox:
        async with asyncio.timeout(12):
            async with sandbox.open_process(["printf", "response"]) as process:
                assert (
                    b"".join([chunk async for chunk in process.stdout]) == b"response"
                )
            assert (await sandbox.execute(["printf", "ready"])).stdout == b"ready"


async def test_guest_repository_file_tools(repo: Path) -> None:
    source = RepositorySource("example/calculator")
    from contextlib import AsyncExitStack
    from tempfile import TemporaryDirectory

    async with AsyncExitStack() as stack:
        directory = stack.enter_context(TemporaryDirectory(prefix="xi-test-"))
        env = await stack.enter_async_context(
            SandboxManager.temporary(
                SandboxConfig(
                    "python:3.11", bridge_socket=Path(directory) / "host.sock"
                )
            )
        )
        git_repo, base = await prepare_repository(SandboxGitExecution(env), repo)
        prepared = PreparedRepository(
            source, repo, base, "main", "xi/test", git_repo.path
        )
        from unittest.mock import Mock

        from xi.application.workspace import ApplyWorkspacePatch, ReadWorkspaceFile
        from xi.domain.environment_config import WebResearchPolicy
        from xi.domain.run import RunId
        from xi.infrastructure.xic import XicRequestHandler

        run_id = RunId("files")

        def resolve(id: RunId) -> GitWorkspace:
            assert id == run_id
            return workspace

        files = WorkspaceRepositoryOperations(resolve)
        xic = XicRequestHandler(
            run_id,
            WebResearchPolicy("disabled"),
            ReadWorkspaceFile(files),
            Mock(),
            ApplyWorkspacePatch(files),
            Mock(),
            Mock(),
            Mock(),
        )
        bridge = await stack.enter_async_context(
            open_guest_tools(env, {"xic": xic.handle})
        )
        workspace = GitWorkspace(env, {source.slug: prepared}, bridge.command)
        assert "calculator.py:" in await workspace.search_files(
            source.slug, "def add", ".", False, 10
        )
        assert (
            await workspace.read_file(source.slug, "calculator.py", 1, 1)
        ).startswith("1\tdef add(")
        preview, release_file = asyncio.Event(), "/tmp/xi-release-output"

        async def report(stdout: str, stderr: str) -> None:
            if "started" in stdout and "waiting" in stderr:
                preview.set()

        command = asyncio.create_task(
            workspace.execute_command(
                f"echo started; echo waiting >&2; while [ ! -f {release_file} ]; do sleep 0.1; done; echo finished",
                source.slug,
                report_output=report,
            )
        )
        try:
            await asyncio.wait_for(preview.wait(), timeout=15)
            assert not command.done()
        finally:
            await env.write(release_file, b"done")
            output = await asyncio.wait_for(command, timeout=15)
        assert output.exit_code == 0 and output.stdout == "started\nfinished\n"
        start = await workspace.snapshot(source.slug, run_start=True)
        update = await workspace.execute_command(
            "xic apply-patch <<'PATCH'\n--- a/metadata.txt\n+++ b/metadata.txt\n@@ -1 +1 @@\n-$Format:%H$\n+updated\nPATCH\n"
            "xic read metadata.txt --line-count 1",
            source.slug,
        )
        assert update.exit_code == 0 and "1\tupdated" in update.stdout, update.stderr
        end = await workspace.snapshot(source.slug, run_start=False)
        patch = await workspace.diff(source.slug, start, end)
        assert isinstance(patch, str) and "+updated" in patch
        assert patch == await workspace.diff(source.slug, base, end)
        assert await workspace.diff(source.slug, end, end) == ""
        paths = await workspace.list_files(source.slug, "**/*.py", 0, 30)
        assert (
            "calculator.py" in paths.splitlines()
            and "tests/test_calculator.py" in paths.splitlines()
        )
        filename = "\u8cc7\u6599:1.md"
        needle = "\u6c7a\u5b9a"
        await env.write(
            f"{git_repo.path}/{filename}",
            ("\u754c" * 2700 + needle + "\n").encode(),
        )
        assert (
            filename
            in (await workspace.list_files(source.slug, "*.md", 0, 30)).splitlines()
        )
        match = await workspace.search_files(source.slug, needle, filename, False, 1)
        assert match.startswith(f"{filename}:1:[...] ") and match.endswith(needle)
        assert "\ufffd" not in match
        await env.write(f"{git_repo.path}/AGENTS.md", b"Root instructions.")
        await env.write(f"{git_repo.path}/tests/AGENTS.md", b"Test conventions.")
        instructions = await workspace.project_instructions(source.slug, "tests/new")
        assert instructions.index("Root instructions.") < instructions.index(
            "Test conventions."
        )
    assert (repo / "metadata.txt").read_text() == "$Format:%H$\n"


def _recovery_session(identifier: str) -> Session:
    return Session(
        SessionId(identifier),
        EnvironmentId("recovery"),
        EnvironmentSpec(
            "Recovery",
            "python:3.11",
            (RepositorySource("example/recovery"),),
            "[network.allowed_https_hosts]\ninherit = false",
        ),
        "Resume work",
        "2026-01-01T00:00:00Z",
    )


async def _exit_with_running_guest(root: Path, identifier: str) -> None:
    session = _recovery_session(identifier)
    runtime = MicrosandboxWorkspaces(
        root,
        WorkbenchSetup(author_name="xi", author_email="xi@test.invalid").open,
        https_environment=package_trust_environment,
    )
    async with runtime.open(session) as workspace:
        target = await workspace.repository("example/recovery")
        await workspace.sandbox.write(
            f"{target.guest_path}/calculator.py", _FIXED.encode()
        )
        recorded = await workspace.execute_command(
            "cat /proc/sys/kernel/random/boot_id > prior-boot && sync",
            target.source.slug,
        )
        assert recorded.exit_code == 0, recorded.stderr
        # Only the child exits. Its host cleanup must not stop the detached guest.
        os._exit(0)


async def test_reopens_worktree_after_worker_exit(repo: Path, tmp_path: Path) -> None:
    root = tmp_path / "sessions"
    session = _recovery_session(uuid4().hex)
    source = session.environment.repositories[0]
    origin = root / session.id.value / "repositories" / source.slug / "origin.git"
    origin.parent.mkdir(parents=True)
    git(repo, "clone", "--bare", str(repo), str(origin))
    runtime = MicrosandboxWorkspaces(
        root,
        WorkbenchSetup(author_name="xi", author_email="xi@test.invalid").open,
        https_environment=package_trust_environment,
    )
    try:
        await asyncio.to_thread(
            subprocess.run,
            [
                sys.executable,
                "-c",
                "import asyncio, runpy, sys\n"
                "from pathlib import Path\n"
                "worker = runpy.run_path(sys.argv[1])[sys.argv[2]]\n"
                "asyncio.run(worker(Path(sys.argv[3]), sys.argv[4]))",
                str(Path(__file__).resolve()),
                _exit_with_running_guest.__name__,
                str(root),
                session.id.value,
            ],
            check=True,
            timeout=180,
        )
        async with runtime.open(session) as resumed:
            target = await resumed.repository(source.slug)
            assert (
                await resumed.sandbox.read(f"{target.guest_path}/calculator.py")
                == _FIXED.encode()
            )
            boots = await resumed.execute_command(
                "cat prior-boot /proc/sys/kernel/random/boot_id", source.slug
            )
            assert boots.exit_code == 0, boots.stderr
            before, after = boots.stdout.splitlines()
            assert before and after and before != after
            tests = await resumed.execute_command(
                "python3 -B -m unittest discover -s tests", source.slug
            )
            assert tests.exit_code == 0, tests.stderr
        assert (repo / "calculator.py").read_text() == _BROKEN
    finally:
        await runtime.delete(session.id)


async def test_offline_guest_uses_native_git_and_gh_with_host_permissions(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import base64
    import json

    import httpx
    from xi.application.environment_config import (
        SaveSessionConfig,
        SaveSessionPolicyRequest,
    )
    from xi.application.publication import PublicationAuthorizationService
    from xi.domain.environment import Environment as SavedEnvironment
    from xi.domain.run import RunId
    from xi.infrastructure.runtime import InMemoryPublicationConfirmationInbox
    from xi.infrastructure.sqlite import (
        SqliteDatabase,
        SqliteEnvironmentRepository,
        SqliteSessionRepository,
        SqliteTransactionScope,
    )

    session = _recovery_session(uuid4().hex)
    slug = session.environment.repositories[0].slug
    root = tmp_path / "sessions"
    origin = root / session.id.value / "repositories" / slug / "origin.git"
    origin.parent.mkdir(parents=True)
    git(repo, "clone", "--bare", str(repo), str(origin))
    upstream = tmp_path / "upstream" / (slug + ".git")
    upstream.parent.mkdir(parents=True)
    git(repo, "clone", "--bare", str(repo), str(upstream))
    git(upstream, "branch", "integration/stack")
    git(upstream, "config", "http.receivepack", "true")
    branch = f"xi/session-{session.id.value}"
    actions: list[str] = []
    allow_pr = False

    db = SqliteDatabase(tmp_path / "settings.db")
    await db.initialize()
    sessions = SqliteSessionRepository(db)
    transaction = SqliteTransactionScope(db)
    async with transaction():
        await SqliteEnvironmentRepository(db).save(
            SavedEnvironment(session.environment_id, session.environment)
        )
        await sessions.add(session)
    save = SaveSessionConfig(sessions, transaction)

    async def policy(read_line: str, pr: str = "deny") -> None:
        text = f'[repositories."{slug}"]\n{read_line}\npush.session_branch="allow"\ncreate_pull_request="{pr}"'
        await save.execute(session.id.value, SaveSessionPolicyRequest(session=text))

    await policy('read="deny"')

    async def credential(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == (slug,) and access in ("read", "push", "pull_request")
        actions.append(access)
        return "host-test-credential-" + access

    def upstream_response(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"]
        if request.url.host == "api.github.com":
            creates_pr = request.method == "POST" and (
                b"createPullRequest" in request.content
                or request.url.path.endswith("/pulls")
            )
            expected_access = "pull_request" if creates_pr else "read"
            assert (
                request.headers["Authorization"]
                == "Bearer host-test-credential-" + expected_access
            )
            if request.url.path == "/" and request.method == "GET":
                return httpx.Response(200, json={})
            if request.url.path == "/graphql":
                if b"createPullRequest" in request.content:
                    assert allow_pr
                    return httpx.Response(
                        200,
                        json={
                            "data": {
                                "createPullRequest": {
                                    "pullRequest": {
                                        "id": "PR",
                                        "url": f"https://github.com/{slug}/pull/57",
                                    }
                                }
                            }
                        },
                    )

                owner, name = slug.split("/")
                query = json.loads(request.content)["query"]
                if "viewer" in query and "repository(" not in query:
                    return httpx.Response(
                        200, json={"data": {"viewer": {"login": owner}}}
                    )
                repository: dict[str, object] = {
                    "id": "Repo",
                    "databaseId": 1,
                    "name": name,
                    "owner": {"login": owner},
                    "defaultBranchRef": {"name": "main"},
                    "viewerPermission": "WRITE",
                    "pullRequest": {
                        "number": 56,
                        "title": "Stack",
                        "url": f"https://github.com/{slug}/pull/56",
                        "state": "OPEN",
                        "baseRefName": "main",
                        "headRefName": branch,
                        "headRefOid": "a" * 40,
                        "author": {"login": owner},
                        "commits": {"nodes": [], "totalCount": 0},
                    },
                    "pullRequests": {
                        "nodes": [],
                        "totalCount": 0,
                        "pageInfo": {"hasNextPage": False},
                    },
                }
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "repository": repository,
                            "repo_000": repository,
                            "viewer": {"login": owner},
                        }
                    },
                )
            if request.url.path == f"/repos/{slug}/pulls/56":
                return httpx.Response(200, text="diff --git a/example b/example\n")
            if request.url.path == f"/repos/{slug}":
                return httpx.Response(200, json={"node_id": "Repo"})
            if request.url.path == f"/repos/{slug}/pulls":
                assert request.method == "POST" and allow_pr
                return httpx.Response(
                    201,
                    json={
                        "node_id": "PR",
                        "html_url": f"https://github.com/{slug}/pull/57",
                    },
                )
            if request.url.path == f"/repos/{slug}/git/ref/heads/{branch}":
                return httpx.Response(
                    200,
                    json={
                        "object": {
                            "sha": git(upstream, "rev-parse", branch).decode().strip()
                        }
                    },
                )
            pytest.fail("Unexpected API request: " + str(request.url))
        assert request.url.host == "github.com"
        receives_push = (
            request.url.path.endswith("/git-receive-pack")
            or request.url.params.get("service") == "git-receive-pack"
        )
        expected_token = "host-test-credential-" + ("push" if receives_push else "read")
        assert (
            base64.b64decode(
                request.headers["Authorization"].removeprefix("Basic ")
            ).decode()
            == "x-access-token:" + expected_token
        )
        env = dict(
            os.environ,
            GIT_PROJECT_ROOT=str(tmp_path / "upstream"),
            GIT_HTTP_EXPORT_ALL="1",
            REQUEST_METHOD=request.method,
            PATH_INFO=request.url.path,
            QUERY_STRING=request.url.query.decode(),
            CONTENT_TYPE=request.headers.get("content-type", ""),
            CONTENT_LENGTH=str(len(request.content)),
            HTTP_GIT_PROTOCOL=request.headers.get("git-protocol", ""),
            REMOTE_USER="xi",
        )
        result = subprocess.run(
            ["git", "http-backend"],
            input=request.content,
            env=env,
            capture_output=True,
            check=True,
        )
        header, body = result.stdout.split(b"\r\n\r\n", 1)
        headers = dict(line.decode().split(": ", 1) for line in header.split(b"\r\n"))
        return httpx.Response(
            int(headers.get("Status", "200 OK").split()[0]),
            headers=headers,
            content=body,
        )

    client_type = httpx.AsyncClient

    def test_client(**_: object) -> httpx.AsyncClient:
        return client_type(transport=httpx.MockTransport(upstream_response))

    monkeypatch.setattr(
        "xi.infrastructure.workbench._workspace_setup.httpx.AsyncClient",
        test_client,
    )
    runtime = MicrosandboxWorkspaces(
        root,
        WorkbenchSetup(
            author_name="xi",
            author_email="xi@example.test",
            github_token=credential,
            authorization=PublicationAuthorizationService(
                InMemoryPublicationConfirmationInbox(), sessions
            ),
        ).open,
        https_environment=package_trust_environment,
    )
    try:
        async with runtime.attach(RunId("native"), session) as workspace:

            async def shell(command: str) -> str:
                result = await workspace.execute_command(command, slug)
                assert result.exit_code == 0, (command, result.stderr)
                return result.stdout.strip()

            assert not workspace.baselines
            with pytest.raises(ValueError, match="Read access was denied"):
                await workspace.execute_command("gh pr view 56 --json title", slug)
            named = f"gh pr view 56 -R {slug} --json title --jq .title"
            assert (await workspace.execute_command(named, None)).exit_code != 0
            assert actions == []
            await policy('# read="deny"')
            remote_view = await workspace.execute_command(named, None)
            assert (remote_view.exit_code, remote_view.stdout.strip()) == (0, "Stack")
            assert not workspace.baselines
            await workspace.execute_command(
                f"mkdir -p /workspace/{slug} && echo keep > /workspace/{slug}/notes",
                None,
            )
            with pytest.raises(RuntimeError):
                await workspace.execute_command("git status", slug)
            preserved = await workspace.execute_command(
                f"cat /workspace/{slug}/notes", None
            )
            assert preserved.stdout.strip() == "keep"
            await workspace.execute_command(f"rm /workspace/{slug}/notes", None)
            chained_view = (
                "gh auth status && echo '---' && gh pr view 56 "
                "--json number,title,state,baseRefName,headRefName,headRefOid,author,url,commits "
                "--jq .title"
            )
            assert (await shell(chained_view)).endswith("---\nStack")
            assert slug in workspace.baselines

            assert (
                await shell("git remote get-url origin")
                == f"https://github.com/{slug}.git"
            )
            await shell("git fetch origin")
            assert "origin/integration/stack" in await shell("git branch -r")
            assert await shell("gh pr view 56 --json title --jq .title") == "Stack"
            assert "diff --git" in await shell("gh pr diff 56")
            assert "host-test-credential" not in await shell("env")
            await shell("git commit --allow-empty -m test && git push origin HEAD")
            assert git(upstream, "rev-parse", branch).decode().strip() == await shell(
                "git rev-parse HEAD"
            )
            result = await workspace.execute_command(
                f"gh api repos/{slug}/pulls -f head={branch} -f base=main -f title=Stack",
                slug,
            )
            assert result.exit_code != 0 and "pull_request" not in actions
            assert "push" in actions
            allow_pr = True
            await policy('# read="deny"', "allow")
            pushes = actions.count("push")
            assert (
                await shell(
                    f"gh pr create -R {slug} --head {branch} --base main --title Stack --body Tested"
                )
                == f"https://github.com/{slug}/pull/57"
            )
            assert actions.count("push") == pushes
            await policy('read="deny"')
            denied = await workspace.execute_command(named, slug)
            assert denied.exit_code != 0
        await policy('# read="deny"')
        async with runtime.attach(RunId("next"), session) as reopened:
            viewed = await reopened.execute_command(
                "gh pr view 56 --json title --jq .title", slug
            )
            assert (viewed.exit_code, viewed.stdout.strip()) == (0, "Stack")
    finally:
        await runtime.delete(session.id)


async def test_xic_disconnect_and_parallel_shells_without_guest_python() -> None:
    from xi_sandbox.guest_bridge import Reply, Request

    waiting, disconnected = asyncio.Event(), asyncio.Event()

    async def handle(request: Request, data: bytes, repository: str | None) -> Reply:
        if data == b"1\n4:wait":
            waiting.set()
            try:
                await asyncio.Event().wait()
            finally:
                disconnected.set()
        return Reply(200, "text/plain", b"ready\n")

    from contextlib import AsyncExitStack
    from tempfile import TemporaryDirectory

    async with AsyncExitStack() as stack:
        directory = stack.enter_context(TemporaryDirectory(prefix="xi-test-"))
        env = await stack.enter_async_context(
            SandboxManager.temporary(
                SandboxConfig(
                    "alpine:3.21", bridge_socket=Path(directory) / "host.sock"
                )
            )
        )
        bridge = await stack.enter_async_context(open_guest_tools(env, {"xic": handle}))
        workspace = GitWorkspace(env, {}, bridge.command)
        first = asyncio.create_task(
            workspace.execute_command(
                "command -v python3 && exit 1; xic wait & child=$!; "
                'while [ ! -f /tmp/release ]; do sleep 0.1; done; kill "$child"; wait "$child"; '
                "while [ ! -f /tmp/disconnected ]; do sleep 0.1; done; xic ready",
                None,
            )
        )
        try:
            async with asyncio.timeout(40):
                await waiting.wait()
                second = await workspace.execute_command(
                    "xic ready && touch /tmp/release", None
                )
                assert second.exit_code == 0 and second.stdout == "ready\n"
                await disconnected.wait()
                await env.write("/tmp/disconnected", b"done")
                result = await first
                assert result.exit_code == 0 and result.stdout == "ready\n"
        finally:
            first.cancel()
            await asyncio.gather(first, return_exceptions=True)
