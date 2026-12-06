import os
import platform
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from persistent_storage import StorageLimits
from xi.application.run import (
    AcknowledgeInstructionDelivery,
    InferenceRequest,
    ListPendingInstructions,
    RunObservation,
    RunObservationService,
    WorkspaceDiff,
)
from xi.application.tool_execution import (
    ListToolExecutions,
    ReadToolOutput,
    ReportToolProgress,
    SearchToolOutput,
    SubmitToolExecution,
    WaitForToolExecutions,
)
from xi.application.workspace import (
    ApplyWorkspacePatch,
    CommitChanges,
    ExecuteWorkspaceCommand,
    ListWorkspaceFiles,
    ReadProjectInstructions,
    ReadWorkspaceFile,
    SearchWorkspaceFiles,
)
from xi.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi.domain.environment_config import WebResearchPolicy
from xi.domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
)
from xi.domain.session import Session, SessionId
from xi.infrastructure.pydantic_agent import (
    CodingTools,
    PydanticCodingAgent,
    PydanticStepHistory,
)
from xi.infrastructure.python_tools import package_trust_environment
from xi.infrastructure.runtime import InMemoryToolExecutionRepository
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteRunQueryService,
    SqliteRuns,
    SqliteSessions,
    SqliteTransactionScope,
    record_observation,
)
from xi.infrastructure.tool_execution import (
    AsyncioToolExecutionRuntime,
    RunHistoryToolExecutionRecorder,
    ToolExecutionScope,
)
from xi.infrastructure.tool_output import FileToolOutputStore
from xi.infrastructure.workbench import (
    MicrosandboxWorkspaces,
    WorkbenchSetup,
    WorkspaceChangeObserver,
    WorkspaceCommandExecutor,
    WorkspaceRepositoryOperations,
)
from xi.infrastructure.workbench._repositories import PreparedRepository
from xi.infrastructure.xic import XicRequestHandler
from xi_sandbox.guest_bridge import Handler

pytestmark = pytest.mark.coding_e2e

_task = (
    "In example/calculator, create calculator.py defining add(a: int, b: int) -> int. "
    "Run a Python assertion for add(2, 3) == 5 and report the result. Do not publish."
)


def _require_virtualization() -> None:
    system, machine = platform.system(), platform.machine()
    if system == "Linux":
        if not os.access("/dev/kvm", os.R_OK | os.W_OK):
            pytest.fail("Coding E2E needs readable/writable /dev/kvm on Linux")
    elif (system, machine) != ("Darwin", "arm64"):
        pytest.fail("Coding E2E needs Linux/KVM or macOS Apple Silicon")


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


async def test_llm_creates_and_verifies_calculator(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        pytest.fail("OPENAI_API_KEY is required for coding E2E")
    _require_virtualization()
    model = os.environ.get("XI_E2E_MODEL", "gpt-4o-mini")
    if ":" not in model:
        model = f"openai:{model}"
    source = RepositorySource("example/calculator")
    spec = EnvironmentSpec("Live", "python:3.11", (source,))
    session = Session(
        SessionId(uuid4().hex),
        EnvironmentId("env"),
        spec,
        "Calculator",
        "2026-01-01T00:00:00Z",
    )
    instruction = Instruction(InstructionId(uuid4().hex), _task, session.created_at)
    run = Run.queue(RunId(uuid4().hex), session.id, instruction).start()
    original = _git(repo, "rev-parse", "HEAD")
    index = (repo / ".git/index").read_bytes()

    async def use_local_origin(
        source: RepositorySource, directory: Path, session_id: str
    ) -> PreparedRepository:
        directory.mkdir(exist_ok=True, parents=True)
        origin = directory / "origin.git"
        if not origin.exists():
            shutil.copytree(repo / ".git", origin)
        head = _git(repo, "symbolic-ref", "--short", "HEAD")
        return PreparedRepository(
            source,
            origin,
            original,
            head,
            f"xi/session-{session_id}",
            f"/workspace/{source.slug}",
        )

    monkeypatch.setattr(
        "xi.infrastructure.workbench._workspace_setup.prepare_origin",
        use_local_origin,
    )

    outputs = FileToolOutputStore(
        tmp_path / "outputs", StorageLimits(8 << 20, 16 << 20, 32 << 20, 0, 100)
    )

    def xic(run_id: RunId, policy: WebResearchPolicy) -> Handler:
        files = WorkspaceRepositoryOperations(runtime.attached)
        return XicRequestHandler(
            run_id,
            policy,
            ReadWorkspaceFile(files),
            SearchWorkspaceFiles(files),
            ApplyWorkspacePatch(files),
            ListWorkspaceFiles(files),
            ReadProjectInstructions(files),
            CommitChanges(files, observations.record),
            read_output=ReadToolOutput(outputs, runs),
            search_output=SearchToolOutput(outputs, runs),
        ).handle

    runtime = MicrosandboxWorkspaces(
        tmp_path / "vms",
        WorkbenchSetup(
            author_name="xi Test", author_email="xi@example.test", xic=xic
        ).open,
        https_environment=package_trust_environment,
    )
    database = SqliteDatabase(tmp_path / "xi.sqlite3")
    await database.initialize()
    transaction = SqliteTransactionScope(database)
    runs = SqliteRuns(database)
    async with transaction():
        await SqliteEnvironments(database).save(
            Environment(session.environment_id, spec)
        )
        await SqliteSessions(database).add(session)
        await runs.add(run)
    events: list[RunObservation] = []

    async def record(event: RunObservation) -> None:
        await record_observation(database, event)
        events.append(event)

    observations = RunObservationService(record, transaction)
    host = WorkspaceChangeObserver(runtime.attach, observations.record)
    queries = SqliteRunQueryService(database)
    repository = InMemoryToolExecutionRepository()
    tool_tasks = AsyncioToolExecutionRuntime(repository)
    recorder = RunHistoryToolExecutionRecorder(repository, transaction, record, runs)
    tool_scope = ToolExecutionScope(repository, tool_tasks, recorder)
    submit_tool = SubmitToolExecution(repository, tool_tasks, recorder)
    list_tools = ListToolExecutions(tool_tasks, repository)
    wait_tools = WaitForToolExecutions(tool_tasks, repository)
    report_progress = ReportToolProgress(tool_tasks, recorder)
    agent = PydanticCodingAgent(
        PydanticStepHistory(tmp_path / "history"),
        model,
        CodingTools(
            ExecuteWorkspaceCommand(
                runs, WorkspaceCommandExecutor(runtime.attached, outputs)
            ),
            report_progress,
        ).for_run,
        ListPendingInstructions(queries.pending_instructions),
        AcknowledgeInstructionDelivery(runs, transaction),
        observations.record,
        submit_tool=submit_tool,
        list_tools=list_tools,
        wait_tools=wait_tools,
        tasks=tool_tasks,
    )
    try:
        async with host.open(run.id, session):
            async with tool_scope.open(run.id):
                answer = await agent.infer(
                    InferenceRequest(run.id, session.id, _task, (source.slug,))
                )
                assert answer.strip()
        assert any(
            isinstance(event.observed, WorkspaceDiff)
            and "diff --git a/calculator.py" in event.observed.patch
            for event in events
        )
        async with runtime.open(session) as workspace:
            target = await workspace.repository(source.slug)
            checked = await workspace.environment.execute(
                [
                    "python3",
                    "-B",
                    "-c",
                    "from calculator import add; assert add(2, 3) == 5",
                ],
                cwd=target.guest_path,
            )
            assert checked.exit_code == 0, checked.stderr.decode()
            head = await workspace.environment.execute(
                ["git", "rev-parse", "HEAD"], cwd=target.guest_path
            )
            assert head.stdout.decode().strip() == original
    finally:
        await runtime.delete(session.id)
    assert not (repo / "calculator.py").exists()
    assert (repo / ".git/index").read_bytes() == index
