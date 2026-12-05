import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

import httpx2
import pytest
from agent_context import ContextBudget
from microsandbox import ExecTimeoutError
from openai import AsyncOpenAI
from persistent_storage import StorageLimits
from pydantic_ai import FunctionToolset
from pydantic_ai.exceptions import ModelRequestRejectedError, ToolFailed
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaThinkingPart,
    DeltaToolCall,
    FunctionModel,
)
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.models.test import TestModel as AgentTestModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai_harness.step_persistence import SqliteStepStore
from xi.application.publication import (
    PublicationAuthorizationService,
    PublishChanges,
)
from xi.application.run import (
    AcknowledgeInstructionDelivery,
    AgentReasoning,
    AgentText,
    ExecutionObservation,
    GenerationPreview,
    InferenceRequest,
    ListPendingInstructions,
    ModelToolResponse,
    ModelUsage,
    RunObservation,
    RunObservationService,
    SendFollowUp,
    SendFollowUpRequest,
    StopRun,
    ToolCall,
    ToolFinished,
    ToolProgress,
    WorkspaceDiff,
)
from xi.application.session_job import SessionJobService
from xi.application.tool_execution import (
    ListToolExecutions,
    ReadToolOutput,
    ReportToolProgress,
    RunToolCleanup,
    SearchToolOutput,
    SubmitToolExecution,
    ToolExecutionRecorder,
    ToolTaskService,
    WaitForToolExecutions,
)
from xi.application.workspace import (
    ApplyWorkspacePatch,
    CommandResult,
    CommitChanges,
    ExecuteWorkspaceCommand,
    ListWorkspaceFiles,
    ReadProjectInstructions,
    ReadWorkspaceFile,
    ReceiveCommandOutput,
    ReportCommandOutput,
    SearchWorkspaceFiles,
    WorkspaceCommit,
)
from xi.domain.environment import Environment as EnvironmentConfig
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.publication import (
    PublicationTarget,
    PublishedCommit,
    PublishedEffect,
    PublishedPullRequest,
    PullRequestProposal,
    PushProposal,
)
from xi.domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    RunSummary,
)
from xi.domain.session import Session, SessionId
from xi.domain.tool_execution import ProcessOutput, ToolConcurrency, ToolExecutionId
from xi.infrastructure.agent_context import AgentContextService, render_context
from xi.infrastructure.pydantic_agent import (
    DEFAULT_CODING_MODEL,
    CodingTools,
    PydanticCodingAgent,
    PydanticStepHistory,
    coding_model_settings,
)
from xi.infrastructure.pydantic_agent._tool_execution import register_tool
from xi.infrastructure.python_tools import package_trust_environment
from xi.infrastructure.runtime import (
    InMemoryPublicationConfirmationInbox,
    InMemorySessionJobQueue,
    InMemorySessionJobRepository,
    InMemoryToolExecutionRepository,
)
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteHistoryQueryService,
    SqliteInstructionSubmissions,
    SqliteRunHistoryQueryService,
    SqliteRunQueryService,
    SqliteRuns,
    SqliteSessions,
    SqliteTransactionScope,
    record_observation,
)
from xi.infrastructure.tool_output import FileToolOutputStore
from xi.infrastructure.workbench import (
    GitHubPublicationGateway,
    GitWorkspace,
    MicrosandboxWorkspaces,
    WorkbenchSetup,
    WorkspaceChangeObserver,
    WorkspaceCommandExecutor,
    WorkspaceRepositoryOperations,
)
from xi.infrastructure.workbench._repositories import PreparedRepository
from xi.infrastructure.xic import XicRequestHandler
from xi_github import GitHubPullRequest, GitHubPullRequests, InstallationToken
from xi_sandbox import Environment


class _Workbench:
    def __init__(self, path: Path) -> None:
        self.db = SqliteDatabase(path / "test.sqlite3")
        self.transaction = SqliteTransactionScope(self.db)
        self.runs = SqliteRuns(self.db)
        self.queries = SqliteRunQueryService(self.db)
        repository = InMemoryToolExecutionRepository()
        self.tool_tasks = ToolTaskService()
        recorder = ToolExecutionRecorder(
            repository, self.transaction, self.record, self.queries
        )
        self.cleanup = RunToolCleanup(
            self.queries, repository, self.tool_tasks, recorder
        )
        self.submit_tool = SubmitToolExecution(repository, self.tool_tasks, recorder)
        self.list_tools = ListToolExecutions(self.queries, repository)
        self.wait_tools = WaitForToolExecutions(
            self.queries, repository, self.tool_tasks
        )
        self.report_progress = ReportToolProgress(self.queries, recorder)
        self.workspace = MicrosandboxWorkspaces(
            path / "vms",
            WorkbenchSetup(author_name="xi", author_email="xi@example.test").open,
            https_environment=package_trust_environment,
        )
        self.outputs = FileToolOutputStore(
            path / "outputs", StorageLimits(8 << 20, 16 << 20, 32 << 20, 0, 100)
        )
        self.history = PydanticStepHistory(path / "history")
        self.contexts = AgentContextService(
            self.queries,
            SqliteRunHistoryQueryService(self.db, self.outputs),
            ContextBudget(32768),
        )
        self.events: list[RunObservation] = []
        self.observations = RunObservationService(self.record, self.transaction)
        self.workspace_host = WorkspaceChangeObserver(
            self.workspace.attach, self.observations.record
        )
        self.source = RepositorySource("example/one")
        self.session = Session(
            SessionId("session"),
            EnvironmentId("env"),
            EnvironmentSpec("Testing", "python:3.11", (self.source,)),
            "Try an agent",
            "2026-01-01T00:00:00Z",
        )

    async def record(self, event: RunObservation) -> None:
        await record_observation(self.db, event)
        self.events.append(event)

    async def initialize(self) -> None:
        await self.db.initialize()
        async with self.transaction():
            await SqliteEnvironments(self.db).save(
                EnvironmentConfig(self.session.environment_id, self.session.environment)
            )
            await SqliteSessions(self.db).add(self.session)

    async def start(self, identifier: str, prompt: str) -> InferenceRequest:
        run = Run.queue(
            RunId(identifier),
            self.session.id,
            Instruction(
                InstructionId(f"input-{identifier}"), prompt, self.session.created_at
            ),
        ).start()
        async with self.transaction():
            await self.runs.add(run)
        return InferenceRequest(
            run.id,
            self.session.id,
            prompt,
            (self.source.slug,),
            await self.contexts.build(run.session_id, run.id, instruction=prompt),
        )

    async def infer(self, agent: PydanticCodingAgent, request: InferenceRequest) -> str:
        try:
            return await agent.infer(request)
        finally:
            await self.cleanup.stop(request.run_id)

    def xic(
        self, run: RunId, publication: PublishChanges | None = None
    ) -> XicRequestHandler:
        files = WorkspaceRepositoryOperations(self.workspace.attached)
        return XicRequestHandler(
            run,
            self.session.web_research,
            ReadWorkspaceFile(files),
            SearchWorkspaceFiles(files),
            ApplyWorkspacePatch(files),
            ListWorkspaceFiles(files),
            ReadProjectInstructions(files),
            CommitChanges(files, self.observations.record),
            publication,
            read_output=ReadToolOutput(self.outputs, self.runs),
            search_output=SearchToolOutput(self.outputs, self.runs),
        )

    def agent(
        self,
        model: Model,
        *,
        model_settings: ModelSettings | None = None,
        publish_preview: Callable[[SessionId, GenerationPreview | None], None]
        | None = None,
    ) -> PydanticCodingAgent:
        return PydanticCodingAgent(
            self.history,
            model,
            CodingTools(
                ExecuteWorkspaceCommand(
                    self.runs,
                    WorkspaceCommandExecutor(self.workspace.attached, self.outputs),
                ),
                self.report_progress,
            ).for_run,
            ListPendingInstructions(self.queries.pending_instructions),
            AcknowledgeInstructionDelivery(self.runs, self.transaction),
            self.observations.record,
            model_settings=model_settings,
            publish_preview=publish_preview,
            submit_tool=self.submit_tool,
            list_tools=self.list_tools,
            wait_tools=self.wait_tools,
            tasks=self.tool_tasks,
        )


async def test_live_generation_preview_tracks_reasoning_arguments_and_text(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("preview", "Edit a file")
    finish_reasoning = asyncio.Event()
    grow_arguments = asyncio.Event()
    finish_arguments = asyncio.Event()
    finish_text = asyncio.Event()
    argument_chunks = 32
    response = "Answer " * 1000

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaThinkingPart] | dict[int, DeltaToolCall]]:
        if len(messages) == 1:
            yield {0: DeltaThinkingPart(content="Inspect the workspace.")}
            await finish_reasoning.wait()
            yield {1: DeltaToolCall(name="shell", json_args='{"command":"--- a')}
            await grow_arguments.wait()
            for _ in range(argument_chunks):
                yield {1: DeltaToolCall(json_args="\\n+++ b")}
            await finish_arguments.wait()
            yield {1: DeltaToolCall(json_args='"}')}
        else:
            yield response
            yield "so far"
            await finish_text.wait()
            yield "."

    updates: asyncio.Queue[GenerationPreview | None] = asyncio.Queue()
    shell_previews: list[GenerationPreview] = []

    def publish(session_id: SessionId, preview: GenerationPreview | None) -> None:
        assert session_id == request.session_id
        if preview is not None and preview.tool_name == "shell":
            shell_previews.append(preview)
        updates.put_nowait(preview)

    agent = workbench.agent(
        FunctionModel(stream_function=stream), publish_preview=publish
    )

    async def wait_for_preview(expected: GenerationPreview) -> None:
        async with asyncio.timeout(5):
            while await updates.get() != expected:
                pass

    task = asyncio.create_task(workbench.infer(agent, request))
    try:
        await wait_for_preview(
            GenerationPreview("preview", "Inspect the workspace.", kind="reasoning")
        )
        assert not any(isinstance(e.observed, AgentReasoning) for e in workbench.events)
        finish_reasoning.set()
        await wait_for_preview(
            GenerationPreview("preview", "command: --- a", "shell", kind="tool")
        )
        grow_arguments.set()
        await wait_for_preview(
            GenerationPreview(
                "preview",
                "command: --- a" + "\n+++ b" * argument_chunks,
                "shell",
                kind="tool",
            )
        )
        assert 1 < len(shell_previews) < argument_chunks
        assert not any(isinstance(e.observed, ToolCall) for e in workbench.events)
        finish_arguments.set()
        await wait_for_preview(
            GenerationPreview("preview", "…" + (response + "so far")[-4096:])
        )
    finally:
        finish_reasoning.set()
        grow_arguments.set()
        finish_arguments.set()
        finish_text.set()
        result = await task
    assert result == response + "so far."
    remaining = [updates.get_nowait() for _ in range(updates.qsize())]
    assert remaining[-1] is None
    events = await SqliteHistoryQueryService(workbench.db).timeline_after(
        request.session_id, 0
    )
    assert events is not None
    reasoning = [event for event in events if event.kind == "reasoning"]
    assert [event.text for event in reasoning] == ["Inspect the workspace."]
    assert reasoning[0].cursor < next(
        event.cursor for event in events if event.kind == "text"
    )


@pytest.mark.parametrize(
    ("model_name", "model_settings", "agent_settings", "expected"),
    [
        (
            "gpt-5.4",
            {},
            coding_model_settings(DEFAULT_CODING_MODEL, None),
            {"effort": "low", "summary": "auto"},
        ),
        (
            "gpt-6-luna",
            {},
            coding_model_settings("openai:gpt-6-luna", None),
            {"summary": "auto"},
        ),
        (
            "gpt-6-luna",
            {},
            coding_model_settings("openai:gpt-6-luna", "high"),
            {"effort": "high", "summary": "auto"},
        ),
        (
            "gpt-6-luna",
            {},
            coding_model_settings("openai:gpt-6-luna", "none"),
            {"effort": "none"},
        ),
        (
            "gpt-4o-mini",
            {},
            coding_model_settings("openai:gpt-4o-mini", None),
            None,
        ),
        ("gpt-5.4", {"thinking": "high"}, None, {"effort": "high"}),
        ("gpt-5.4", {"thinking": False}, None, {"effort": "none"}),
    ],
)
async def test_generation_preview_respects_model_settings(
    tmp_path: Path,
    model_name: str,
    model_settings: ModelSettings,
    agent_settings: ModelSettings | None,
    expected: dict[str, str] | None,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("openai-settings", "Inspect the repository")
    captures: list[dict[str, object]] = []

    def capture(outgoing: httpx2.Request) -> httpx2.Response:
        assert outgoing.url.path == "/v1/responses"
        captures.append(json.loads(outgoing.content))
        return httpx2.Response(
            400,
            json={
                "error": {
                    "message": "Captured request",
                    "type": "invalid_request_error",
                }
            },
        )

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(capture)) as client:
        model = OpenAIResponsesModel(
            model_name,
            provider=OpenAIProvider(
                openai_client=AsyncOpenAI(api_key="test", http_client=client)
            ),
            settings=model_settings,
        )
        agent = workbench.agent(
            model,
            model_settings=agent_settings,
            publish_preview=lambda _session, _preview: None,
        )
        with pytest.raises(ModelRequestRejectedError):
            await workbench.infer(agent, request)

    assert len(captures) == 1
    if expected is None:
        assert "reasoning" not in captures[0]
    else:
        assert captures[0]["reasoning"] == {"context": "all_turns", **expected}


async def test_inference_uses_summaries_without_opening_a_workspace(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    model = AgentTestModel(call_tools=[], custom_output_text="Done")
    agent = workbench.agent(model)
    first = await workbench.start("first", "Run one")
    assert await workbench.infer(agent, first) == "Done"
    requests = model.last_model_request_parameters
    assert requests is not None
    assert {
        tool.name: set(tool.parameters_json_schema["properties"])
        for tool in requests.function_tools
    } == {
        "shell": {"command", "repository"},
        "get_tool_status": {"execution_id"},
        "list_tool_executions": set(),
        "wait_tools": {"execution_ids", "timeout_seconds"},
    }

    store = SqliteStepStore(
        database=tmp_path / "history" / workbench.session.id.value / "steps.sqlite3"
    )
    assert await store.latest_snapshot(run_id=first.run_id.value) is not None
    run = await workbench.runs.get(first.run_id)
    assert run is not None
    async with workbench.transaction():
        await workbench.runs.save(
            run.finish("completed", "Done").with_summary(
                RunSummary("Earlier work", "The earlier task was completed.")
            )
        )
    second = await workbench.start("second", "Run two")
    workbench.events.clear()
    assert await workbench.infer(agent, second) == "Done"
    assert {event.run_id for event in workbench.events} == {second.run_id}
    snapshot = await store.latest_snapshot(run_id=second.run_id.value)
    assert snapshot is not None
    assert "Run one" not in repr(snapshot.messages)
    assert "Earlier work" in repr(snapshot.messages)
    assert "The earlier task was completed." in repr(snapshot.messages)
    assert "Run two" in repr(snapshot.messages)
    await workbench.history.delete(workbench.session.id)
    assert not (tmp_path / "history" / workbench.session.id.value).exists()


async def test_inference_can_finish_after_more_than_sixty_model_turns(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("long-run", "Finish the task")
    final_turn = 61
    model_turns = 0

    async def stream(
        _: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        nonlocal model_turns
        model_turns += 1
        if model_turns < final_turn:
            yield {0: DeltaToolCall(name="list_tool_executions", json_args="{}")}
        else:
            yield "Done"

    agent = workbench.agent(FunctionModel(stream_function=stream))
    assert await workbench.infer(agent, request) == "Done"
    assert model_turns == final_turn


@pytest.mark.parametrize("decision", ["allow", "deny", "stop_during_push"])
async def test_xic_calls_the_publication_use_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision: str
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("run", "Open a PR")
    repo = PreparedRepository(
        workbench.source,
        tmp_path / "origin.git",
        "a" * 40,
        "main",
        "xi/session-session",
        "/workspace/example/one",
    )
    workspace = GitWorkspace(cast(Environment, object()), {workbench.source.slug: repo})
    pull_requests = GitHubPullRequests()
    steps: list[str] = []
    pushing, complete_push = asyncio.Event(), asyncio.Event()

    @asynccontextmanager
    async def open_workspace(
        _: Session, *, run_id: RunId
    ) -> AsyncGenerator[GitWorkspace]:
        yield workspace

    async def head(_: GitWorkspace, selected: PreparedRepository) -> str:
        assert selected == repo
        return "b" * 40

    async def push(
        _: GitWorkspace, selected: PreparedRepository, *, expected_commit: str
    ) -> str:
        assert selected == repo and expected_commit == "b" * 40
        assert steps == ["confirmed"]
        steps.append("push")
        if decision == "stop_during_push":
            pushing.set()
            await complete_push.wait()
        return expected_commit

    async def snapshot(_: GitWorkspace, selected: str, *, run_start: bool) -> str:
        return "a" * 40 if run_start else "b" * 40

    async def diff(_: GitWorkspace, selected: str, before: str, after: str) -> str:
        assert selected == repo.source.slug
        return "+code"

    async def create(
        repository: str,
        *,
        head: str,
        base: str,
        title: str,
        body: str,
        token: InstallationToken,
    ) -> GitHubPullRequest:
        assert (repository, head, base, token) == (
            repo.source.slug,
            repo.branch,
            repo.base_branch,
            repo.token,
        )
        assert title == "Change" and body == "Tested"
        assert steps == ["confirmed", "push", "confirmed PR"]
        steps.append("pr")
        return GitHubPullRequest(
            "https://github.com/example/one/pull/1", "Existing PR title"
        )

    monkeypatch.setattr(workbench.workspace, "open", open_workspace)
    monkeypatch.setattr(GitWorkspace, "publishable_commit", head)
    monkeypatch.setattr(GitWorkspace, "push", push)
    monkeypatch.setattr(GitWorkspace, "snapshot", snapshot)
    monkeypatch.setattr(GitWorkspace, "diff", diff)

    async def remote_head(_: PreparedRepository) -> str | None:
        return "b" * 40 if "push" in steps else None

    monkeypatch.setattr(
        "xi.infrastructure.workbench._publication_gateway.remote_head",
        remote_head,
    )
    monkeypatch.setattr(pull_requests, "create", create)

    authorization = PublicationAuthorizationService(
        InMemoryPublicationConfirmationInbox()
    )
    confirmed: list[PublishedEffect] = []

    async def record(effect: PublishedEffect) -> None:
        confirmed.append(effect)

    publication = PublishChanges(
        workbench.runs,
        GitHubPublicationGateway(workbench.workspace.attached, pull_requests),
        authorization,
        record,
        workbench.transaction,
    )
    handler = workbench.xic(request.run_id, publication)
    async with workbench.workspace_host.open(request.run_id, workbench.session):
        task = asyncio.create_task(
            handler.execute(
                ["create-pull-request", "Change", "--body", "Tested"],
                "",
                repo.source.slug,
            )
        )
        try:
            async with asyncio.timeout(5):
                while not (
                    pending := authorization.state(workbench.session.id).pending
                ):
                    await asyncio.sleep(0.005)
            assert steps == [] and confirmed == []
            [confirmation] = pending
            target = PublicationTarget(repo.source.slug, repo.branch)
            assert confirmation.run_id == request.run_id
            assert confirmation.proposal == PushProposal(target, "b" * 40)
            steps.append("confirmed")
            assert authorization.decide(
                workbench.session.id,
                confirmation.id,
                "deny" if decision == "deny" else "once",
            )
            if decision == "stop_during_push":
                await asyncio.wait_for(pushing.wait(), timeout=5)
                queue = InMemorySessionJobQueue(
                    SessionJobService(InMemorySessionJobRepository()),
                    workbench.db.after_commit,
                )
                await StopRun(workbench.runs, workbench.transaction, queue).execute(
                    request.session_id.value, request.run_id.value
                )
                task.cancel()
                await asyncio.sleep(0)
                complete_push.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                if decision == "allow":
                    async with asyncio.timeout(5):
                        while not (
                            pending := authorization.state(workbench.session.id).pending
                        ):
                            await asyncio.sleep(0.005)
                    [pr] = pending
                    assert pr.proposal == PullRequestProposal(
                        target, "b" * 40, repo.base_branch, "Change", "Tested"
                    )
                    steps.append("confirmed PR")
                    assert authorization.decide(workbench.session.id, pr.id, "once")
                if decision == "deny":
                    with pytest.raises(PermissionError, match="denied"):
                        await task
                else:
                    assert await task == "https://github.com/example/one/pull/1"
        finally:
            complete_push.set()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    if decision == "allow":
        assert steps == ["confirmed", "push", "confirmed PR", "pr"]
        assert confirmed == [
            PublishedCommit(request.run_id, target, "b" * 40),
            PublishedPullRequest(
                request.run_id,
                target,
                "b" * 40,
                "https://github.com/example/one/pull/1",
                "Existing PR title",
            ),
        ]
    elif decision == "deny":
        assert steps == ["confirmed"]
        assert confirmed == []
    else:
        assert steps == ["confirmed", "push"]
        assert confirmed == [PublishedCommit(request.run_id, target, "b" * 40)]

    assert any(
        isinstance(event.observed, WorkspaceDiff) and event.observed.patch == "+code"
        for event in workbench.events
    )
    with pytest.raises(RuntimeError, match="no active workspace"):
        workbench.workspace.attached(request.run_id)


async def test_pending_instructions_preserve_order_until_run_stops(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    pending = ListPendingInstructions(workbench.queries.pending_instructions)
    with pytest.raises(RuntimeError, match="must still exist"):
        await pending.execute(RunId("unknown"))
    req = await workbench.start("active", "start")
    run = await workbench.runs.get(req.run_id)
    assert run is not None
    first = Instruction(InstructionId("z"), "First", "now")
    second = Instruction(InstructionId("a"), "Second", "now")
    updated = run.accept_instruction(first).accept_instruction(second)
    async with workbench.transaction():
        await workbench.runs.save(updated)
    assert await pending.execute(req.run_id) == [first, second]
    async with workbench.transaction():
        await workbench.runs.save(updated.request_stop())
    assert await pending.execute(req.run_id) == []


@pytest.mark.parametrize("arrival", ["before_first_request", "during_final_response"])
async def test_agent_adapter_reads_and_acknowledges_live_instructions(
    tmp_path: Path, arrival: str
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("live", "Run one")
    prompts = ("Keep the public API", "Add tests as well")
    requests: list[list[str]] = []
    send_follow_up = SendFollowUp(
        workbench.runs,
        SqliteInstructionSubmissions(workbench.db),
        workbench.transaction,
    )

    async def send() -> None:
        for prompt in prompts:
            await send_follow_up.execute(
                request.session_id.value,
                request.run_id.value,
                SendFollowUpRequest(prompt=prompt),
            )

    if arrival == "before_first_request":
        await send()

    async def stream(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str]:
        requests.append(
            [
                part.content
                for message in messages
                if isinstance(message, ModelRequest)
                for part in message.parts
                if isinstance(part, UserPromptPart) and isinstance(part.content, str)
            ]
        )
        if len(requests) == 1 and arrival == "during_final_response":
            await send()
            yield "This would otherwise finish."
        else:
            yield "Finished with the follow-up."

    assert (
        await workbench.infer(
            workbench.agent(FunctionModel(stream_function=stream)), request
        )
        == "Finished with the follow-up."
    )
    run = await workbench.runs.get(request.run_id)
    assert run is not None
    assert [
        entry.instruction.prompt for entry in run.live_inputs if entry.delivered
    ] == list(prompts)
    assert len(requests) == (1 if arrival == "before_first_request" else 2)
    assert requests[-1] == ["Run one", *prompts]
    if len(requests) == 2:
        assert requests[0] == ["Run one"]

    store = SqliteStepStore(
        database=tmp_path / "history" / request.session_id.value / "steps.sqlite3"
    )
    snapshot = await store.latest_snapshot(run_id=request.run_id.value)
    assert snapshot is not None
    assert all(prompt in repr(snapshot.messages) for prompt in prompts)


async def test_cancelling_inference_releases_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("stop", "Start work")
    waiting, stream_closed, workspace_closed = (asyncio.Event() for _ in range(3))

    @asynccontextmanager
    async def open_workspace(
        _: Session, *, run_id: RunId
    ) -> AsyncGenerator[GitWorkspace]:
        try:
            yield GitWorkspace(cast(Environment, object()), {})
        finally:
            workspace_closed.set()

    monkeypatch.setattr(workbench.workspace, "open", open_workspace)

    async def stream(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
        try:
            yield "Starting work."
            waiting.set()
            await asyncio.Event().wait()
        finally:
            stream_closed.set()

    agent = workbench.agent(FunctionModel(stream_function=stream))

    async def infer_in_workspace() -> str:
        async with workbench.workspace_host.open(request.run_id, workbench.session):
            return await workbench.infer(agent, request)

    async with asyncio.timeout(5):
        task = asyncio.create_task(infer_in_workspace())
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert stream_closed.is_set()
    assert workspace_closed.is_set()
    with pytest.raises(RuntimeError, match="no active workspace"):
        workbench.workspace.attached(request.run_id)


async def test_workspace_tools_use_the_attached_run_not_a_model_argument(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("tools", "Change the repository")
    active = GitWorkspace(cast(Environment, object()), {})
    calls: list[tuple[str, str | None]] = []

    @asynccontextmanager
    async def open_workspace(
        _: Session, *, run_id: RunId
    ) -> AsyncGenerator[GitWorkspace]:
        yield active

    async def execute(
        self: GitWorkspace,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput,
        report_output: ReportCommandOutput | None = None,
    ) -> int:
        assert self is active
        calls.append((command, repository))
        assert report_output is not None
        await report_output("in progress", "")
        await receive_output("stdout", b"ok")
        return 0

    async def commit(
        self: GitWorkspace, repository: str, message: str
    ) -> WorkspaceCommit:
        assert self is active
        calls.append((message, repository))
        return WorkspaceCommit(repository, "a" * 40)

    monkeypatch.setattr(workbench.workspace, "open", open_workspace)
    monkeypatch.setattr(GitWorkspace, "stream_command", execute)
    monkeypatch.setattr(GitWorkspace, "commit_changes", commit)
    model = AgentTestModel(call_tools=["shell"], custom_output_text="Done")
    agent = workbench.agent(model)
    async with workbench.workspace_host.open(request.run_id, workbench.session):
        assert await workbench.infer(agent, request) == "Done"
        assert (
            await workbench.xic(request.run_id).execute(
                ["commit", "message"], "", workbench.source.slug
            )
            == "a" * 40
        )
    assert len(calls) == 2
    observed = [event.observed for event in workbench.events]
    call = next(
        event
        for event in observed
        if isinstance(event, ToolCall) and event.name == "shell"
    )
    output = next(
        event
        for event in observed
        if isinstance(event, ToolFinished)
        and event.outcome == "completed"
        and event.name == "shell"
    )
    assert call.call_id and output.call_id == call.call_id
    assert (
        ToolProgress("shell", call.call_id, ProcessOutput("in progress", ""))
        in observed
    )
    assert isinstance(json.loads(call.arguments), dict)
    detail = json.loads(output.detail)
    assert detail == {
        "exit_code": 0,
        "stdout": "ok",
        "stderr": "",
        "execution_id": call.execution_id.value,
        "execution_status": "exited",
        "error": None,
        "stdout_bytes": 2,
        "stderr_bytes": 0,
        "stdout_saved_bytes": 2,
        "stderr_saved_bytes": 0,
        "output_status": "complete",
        "output_error": None,
    }
    page = await workbench.outputs.read(
        request.session_id, call.execution_id, "stdout", 0, 2
    )
    assert page.data == b"ok"
    with pytest.raises(RuntimeError, match="no active workspace"):
        await ExecuteWorkspaceCommand(
            workbench.runs,
            WorkspaceCommandExecutor(workbench.workspace.attached, workbench.outputs),
        ).execute(request.run_id, call.execution_id, "git status")


async def test_shell_timeout_is_recorded_before_workspace_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("stalled", "Install uv")
    active = GitWorkspace(cast(Environment, object()), {})
    cleanup, release = asyncio.Event(), asyncio.Event()

    @asynccontextmanager
    async def open_workspace(
        _: Session, *, run_id: RunId
    ) -> AsyncGenerator[GitWorkspace]:
        try:
            yield active
        finally:
            cleanup.set()
            await release.wait()

    async def timeout(
        self: GitWorkspace,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput,
        report_output: ReportCommandOutput | None = None,
    ) -> int:
        await receive_output("stderr", b"last diagnostic")
        raise ExecTimeoutError("guest command exceeded 120 seconds")

    monkeypatch.setattr(workbench.workspace, "open", open_workspace)
    monkeypatch.setattr(GitWorkspace, "stream_command", timeout)
    agent = workbench.agent(AgentTestModel(call_tools=["shell"]))

    async def run() -> None:
        async with workbench.workspace_host.open(request.run_id, workbench.session):
            await workbench.infer(agent, request)

    task = asyncio.create_task(run())
    try:
        await asyncio.wait_for(cleanup.wait(), timeout=5)
        assert not task.done()
        failure = next(
            event.observed
            for event in reversed(workbench.events)
            if isinstance(event.observed, ToolFinished)
            and event.observed.name == "shell"
        )
        assert isinstance(failure, ToolFinished) and failure.outcome == "failed"
        detail = json.loads(failure.detail)
        assert detail["execution_status"] == "timed_out"
        assert detail["stderr"] == "last diagnostic"
        assert detail["stderr_saved_bytes"] == 15
        assert any(
            isinstance(event.observed, ToolCall)
            and event.observed.call_id == failure.call_id
            for event in workbench.events
        )
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)
    assert task.exception() is None or isinstance(task.exception(), ToolFailed)


async def test_continues_after_failure_before_the_first_model_checkpoint(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    first = await workbench.start("first", "Repair the parser")

    async def fail(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
        raise RuntimeError("Provider unavailable")
        yield ""

    with pytest.raises(RuntimeError, match="Provider unavailable"):
        await workbench.infer(
            workbench.agent(FunctionModel(stream_function=fail)), first
        )
    async with workbench.transaction():
        run = await workbench.runs.get(first.run_id)
        assert run is not None
        pending = Instruction(
            InstructionId("pending"), "Undelivered input", run.created_at
        )
        await workbench.runs.save(
            run.accept_instruction(pending).finish("failed", "Provider unavailable")
        )

    second = await workbench.start("second", "Continue from where you stopped")
    requests: list[list[ModelMessage]] = []

    async def observe(messages: list[ModelMessage], _: AgentInfo) -> AsyncIterator[str]:
        requests.append(messages)
        yield "Continued"

    assert (
        await workbench.infer(
            workbench.agent(FunctionModel(stream_function=observe)), second
        )
        == "Continued"
    )
    prompts = [
        p.content
        for message in requests[0]
        if isinstance(message, ModelRequest)
        for p in message.parts
        if isinstance(p, UserPromptPart)
    ]
    assert prompts[-1] == "Continue from where you stopped"
    assert "Repair the parser" in render_context(second.context)
    assert "Run status: failed" in render_context(second.context)
    assert "Undelivered input" in render_context(second.context)
    assert any("Repair the parser" in repr(message) for message in requests[0])


async def test_combines_summary_and_raw_fallback_in_run_order(tmp_path: Path) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    first = await workbench.start("saved", "First task")
    await workbench.infer(
        workbench.agent(
            AgentTestModel(call_tools=[], custom_output_text="First answer")
        ),
        first,
    )
    run = await workbench.runs.get(first.run_id)
    assert run is not None
    async with workbench.transaction():
        await workbench.runs.save(
            run.finish("completed", "First answer").with_summary(
                RunSummary("Saved task", "First answer")
            )
        )

    second = await workbench.start("lost", "Second task")
    run = await workbench.runs.get(second.run_id)
    assert run is not None
    follow = Instruction(InstructionId("follow"), "Delivered follow-up", run.created_at)
    async with workbench.transaction():
        await workbench.runs.save(
            run.accept_instruction(follow)
            .record_delivery(follow.id)
            .finish("process_lost")
        )
        cancelled = Run.queue(
            RunId("cancelled"),
            run.session_id,
            Instruction(InstructionId("unused"), "Withdrawn task", run.created_at),
        )
        await workbench.runs.add(cancelled)
        await workbench.runs.save(cancelled.cancel_queued())
    third = await workbench.start("third", "Continue")
    messages = render_context(third.context)
    assert (
        messages.index("First answer")
        < messages.index("Second task")
        < messages.index("Delivered follow-up")
    )
    assert "Withdrawn task" not in messages


async def test_inference_with_an_custom_toolset(tmp_path: Path) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("run", "Check the fixture")
    called: list[RunId] = []

    def for_run(run_id: RunId) -> FunctionToolset[object]:
        def inspect_fixture() -> str:
            called.append(run_id)
            return "x" * 30_000

        toolset: FunctionToolset[object] = FunctionToolset(
            instructions="Use inspect_fixture."
        )
        register_tool(
            toolset,
            "inspect_fixture",
            inspect_fixture,
            concurrency=ToolConcurrency.INDEPENDENT,
        )
        return toolset

    agent = PydanticCodingAgent(
        workbench.history,
        AgentTestModel(call_tools=["inspect_fixture"], custom_output_text="Done"),
        for_run,
        ListPendingInstructions(workbench.queries.pending_instructions),
        AcknowledgeInstructionDelivery(workbench.runs, workbench.transaction),
        workbench.observations.record,
        submit_tool=workbench.submit_tool,
        list_tools=workbench.list_tools,
        wait_tools=workbench.wait_tools,
        tasks=workbench.tool_tasks,
    )
    assert await workbench.infer(agent, request) == "Done"
    assert called == [request.run_id]
    assert any(
        isinstance(e.observed, ToolFinished)
        and e.observed.outcome == "completed"
        and e.observed.name == "inspect_fixture"
        for e in workbench.events
    )
    store = SqliteStepStore(database=tmp_path / "history" / "session" / "steps.sqlite3")
    snapshots = await store.list_snapshots(run_id=request.run_id.value)
    tool_history_size = len(ModelMessagesTypeAdapter.dump_json(snapshots[0].messages))
    assert tool_history_size >= 30_000
    assert any(
        isinstance(e.observed, ModelUsage)
        and e.observed.requests == 1
        and e.observed.history_tokens_estimate == (tool_history_size + 2) // 3
        for e in workbench.events
    )


async def test_streamed_model_usage_records_current_run_and_estimated_cost(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    model = AgentTestModel(
        call_tools=[],
        custom_output_text="Done",
        model_name="gpt-4o-mini",
        profile={"context_window": 100_000},
    )
    model._system = "openai"
    agent = workbench.agent(model)
    first = await workbench.start("first", "Run one")
    await workbench.infer(agent, first)
    recorded = [
        event.observed
        for event in workbench.events
        if isinstance(event.observed, ModelUsage)
    ]
    assert recorded
    usage = recorded[-1]
    assert usage.requests == 1 and usage.tool_calls == 0
    assert usage.input_tokens > 0 and usage.output_tokens > 0
    assert usage.cost_usd is not None and usage.cost_usd > 0
    assert usage.peak_context_window_used is not None
    assert 0 < usage.peak_context_window_used < 1
    assert usage.history_tokens_estimate is not None
    assert usage.history_tokens_estimate > 0


async def test_interrupted_stream_records_partial_context_window_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    model = AgentTestModel(
        call_tools=[],
        custom_output_text="A partial streamed response with enough content to record usage.",
        model_name="gpt-4o-mini",
        profile={"context_window": 100_000},
    )
    model._system = "openai"
    request = await workbench.start("interrupted", "Stream and stop")
    task: asyncio.Task[str] | None = None
    record = workbench.observations.record

    async def cancel_after_text(
        run_id: RunId, observation: ExecutionObservation
    ) -> None:
        await record(run_id, observation)
        if isinstance(observation, AgentText) and task is not None:
            task.cancel()
            await asyncio.sleep(0)

    monkeypatch.setattr(workbench.observations, "record", cancel_after_text)
    task = asyncio.create_task(workbench.agent(model).infer(request))
    with pytest.raises(asyncio.CancelledError):
        await task

    recorded = [
        event.observed
        for event in workbench.events
        if isinstance(event.observed, ModelUsage)
    ]
    assert recorded
    usage = recorded[-1]
    assert usage.input_tokens > 0 and usage.output_tokens > 0
    assert usage.peak_context_window_used is not None
    assert 0 < usage.peak_context_window_used < 1


@pytest.mark.parametrize(
    ("tool", "argument"), [("apply_patch", "patch"), ("read_file", "path")]
)
async def test_workspace_tool_errors_do_not_exhaust_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: str, argument: str
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("patch", "Edit a file")

    async def apply(
        _: ApplyWorkspacePatch, run_id: RunId, repository: str, patch: str
    ) -> str:
        if patch != "corrected":
            raise ValueError("Missing context")
        return "Applied"

    async def read(
        _: ReadWorkspaceFile,
        run_id: RunId,
        repository: str,
        path: str,
        start_line: int,
        line_count: int,
    ) -> str:
        if path != "corrected":
            raise ValueError("No such path")
        return "File contents"

    monkeypatch.setattr(ApplyWorkspacePatch, "execute", apply)
    monkeypatch.setattr(ReadWorkspaceFile, "execute", read)

    xic = workbench.xic(request.run_id)

    async def invoke(value: str) -> str:
        if tool == "apply_patch":
            return await xic.execute(["apply-patch"], value, "example/one")
        return await xic.execute(["read", value], "", "example/one")

    for value in ("invalid", "ambiguous"):
        with pytest.raises(ValueError):
            await invoke(value)
    assert await invoke("corrected") in ("Applied", "File contents")


def _execution_id(receipt: object) -> str:
    assert isinstance(receipt, dict)
    value = cast(dict[str, object], receipt)["execution_id"]
    assert isinstance(value, str) and value
    return value


@pytest.mark.parametrize("fails", [False, True])
async def test_pending_tool_returns_to_its_original_call_after_independent_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    from pydantic_ai.exceptions import ToolFailed
    from pydantic_ai.messages import TextContent

    monkeypatch.setattr(
        "xi.application.tool_execution._use_cases.submit_tool_execution._INITIAL_WAIT_SECONDS",
        0.02,
    )
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("run", "Inspect the fixture while searching")
    entered, release = asyncio.Event(), asyncio.Event()
    order: list[str] = []

    async def search() -> str:
        order.append("search")
        entered.set()
        await release.wait()
        if fails:
            raise ToolFailed("search failed")
        return "search complete"

    async def inspect_fixture() -> str:
        order.append("inspect_fixture")
        return "fixture ready"

    async def stream(
        messages: list[ModelMessage], _: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        parts = [p for m in messages if isinstance(m, ModelRequest) for p in m.parts]
        returns = {
            p.tool_call_id: p.content for p in parts if isinstance(p, ToolReturnPart)
        }
        if "lookup" not in returns:
            yield {
                0: DeltaToolCall(name="search", json_args="{}", tool_call_id="lookup")
            }
        elif "inspect" not in returns:
            # Only the blocked search needs an accelerated yield. Keep the normal
            # budget for the inline call, including its SQLite observation.
            monkeypatch.undo()
            receipt = returns["lookup"]
            execution_id = _execution_id(receipt)
            assert execution_id != "lookup"
            assert receipt in (
                {"execution_id": execution_id, "tool": "search", "status": "queued"},
                {"execution_id": execution_id, "tool": "search", "status": "running"},
            )
            await entered.wait()
            yield "The search is still running."
            yield {
                0: DeltaToolCall(
                    name="inspect_fixture", json_args="{}", tool_call_id="inspect"
                )
            }
        elif "check" not in returns:
            assert returns["inspect"] == "fixture ready"
            execution_id = _execution_id(returns["lookup"])
            yield {
                0: DeltaToolCall(
                    name="wait_tools",
                    json_args=json.dumps(
                        {"execution_ids": [execution_id], "timeout_seconds": 0}
                    ),
                    tool_call_id="check",
                ),
                1: DeltaToolCall(
                    name="get_tool_status",
                    json_args=json.dumps({"execution_id": execution_id}),
                    tool_call_id="status",
                ),
                2: DeltaToolCall(
                    name="list_tool_executions", json_args="{}", tool_call_id="list"
                ),
            }
        elif not release.is_set():
            running = {
                "execution_id": _execution_id(returns["lookup"]),
                "tool": "search",
                "status": "running",
            }
            assert returns["check"] == [running]
            assert returns["status"] == running
            listed = cast(list[dict[str, object]], returns["list"])
            assert len(listed) == 2
            assert running in listed
            assert any(tool["tool"] == "inspect_fixture" for tool in listed)
            # Give the model a chance to finish while the search is still pending.
            asyncio.get_running_loop().call_later(0.05, release.set)
            yield "Waiting for the search."
        else:
            framed = [
                item.content
                for p in parts
                if isinstance(p, UserPromptPart) and not isinstance(p.content, str)
                for item in p.content
                if isinstance(item, TextContent)
            ]
            expected = "search failed" if fails else "search complete"
            assert framed.count(expected) == 1
            assert 'tool_call_id="lookup"' in framed[framed.index(expected) - 1]
            yield "Done"

    toolset: FunctionToolset[object] = FunctionToolset()
    register_tool(toolset, "search", search, concurrency=ToolConcurrency.INDEPENDENT)
    register_tool(
        toolset,
        "inspect_fixture",
        inspect_fixture,
        concurrency=ToolConcurrency.INDEPENDENT,
    )

    agent = PydanticCodingAgent(
        workbench.history,
        FunctionModel(stream_function=stream),
        lambda _: toolset,
        ListPendingInstructions(workbench.queries.pending_instructions),
        AcknowledgeInstructionDelivery(workbench.runs, workbench.transaction),
        workbench.observations.record,
        submit_tool=workbench.submit_tool,
        list_tools=workbench.list_tools,
        wait_tools=workbench.wait_tools,
        tasks=workbench.tool_tasks,
    )
    async with asyncio.timeout(5):
        assert await workbench.infer(agent, request) == "Done"
    assert order == ["search", "inspect_fixture"]
    assert [
        e.observed
        for e in workbench.events
        if isinstance(e.observed, ToolFinished) and e.observed.call_id == "lookup"
    ] == [
        ToolFinished(
            "lookup",
            "search",
            "failed" if fails else "completed",
            "search failed" if fails else "search complete",
        )
    ]
    assert {
        e.observed.name
        for e in workbench.events
        if isinstance(e.observed, ModelToolResponse)
    } == {"wait_tools", "get_tool_status", "list_tool_executions"}


async def test_stop_cancels_both_running_shell_invocations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "xi.application.tool_execution._use_cases.submit_tool_execution._INITIAL_WAIT_SECONDS",
        0.1,
    )
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("run", "Start two commands")
    received, cancelled, preview_ready = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    started: dict[str, ToolExecutionId] = {}

    async def command(
        _: ExecuteWorkspaceCommand,
        run_id: RunId,
        execution_id: ToolExecutionId,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput | None = None,
        report_output: ReportCommandOutput | None = None,
    ) -> CommandResult:
        started[command] = execution_id
        assert report_output is not None
        await report_output("collecting tests", "")
        preview_ready.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
        raise AssertionError("the command should be cancelled")

    monkeypatch.setattr(ExecuteWorkspaceCommand, "execute", command)

    async def stream(
        messages: list[ModelMessage], _: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        receipts = {
            p.tool_call_id: p.content
            for m in messages
            if isinstance(m, ModelRequest)
            for p in m.parts
            if isinstance(p, ToolReturnPart)
        }
        if not receipts:
            yield {
                i: DeltaToolCall(
                    name="shell",
                    json_args=json.dumps({"command": name}),
                    tool_call_id=name,
                )
                for i, name in enumerate(["first", "second"])
            }
        elif "check" not in receipts:
            await preview_ready.wait()
            ids = [_execution_id(receipts[name]) for name in ("first", "second")]
            assert ids == [started[name].value for name in ("first", "second")]
            yield {
                0: DeltaToolCall(
                    name="wait_tools",
                    json_args=json.dumps({"execution_ids": ids, "timeout_seconds": 0}),
                    tool_call_id="check",
                )
            }
        else:
            assert receipts["check"] == [
                {
                    "execution_id": _execution_id(receipts["first"]),
                    "tool": "shell",
                    "status": "running",
                    "progress": {"stdout": "collecting tests", "stderr": ""},
                },
                {
                    "execution_id": _execution_id(receipts["second"]),
                    "tool": "shell",
                    "status": "running",
                    "progress": {"stdout": "collecting tests", "stderr": ""},
                },
            ]
            received.set()
            yield "Tests are running."
            await asyncio.Event().wait()

    agent = workbench.agent(FunctionModel(stream_function=stream))
    task = asyncio.create_task(workbench.infer(agent, request))
    try:
        async with asyncio.timeout(5):
            await received.wait()
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert cancelled.is_set()
    assert sorted(started) == ["first", "second"]


async def test_reused_model_call_id_records_the_refusal_without_settling_twice(
    tmp_path: Path,
) -> None:
    workbench = _Workbench(tmp_path)
    await workbench.initialize()
    request = await workbench.start("duplicate", "Read twice")
    executed: list[int] = []

    async def inspect_file(index: int) -> str:
        executed.append(index)
        return f"result {index}"

    async def stream(
        messages: list[ModelMessage], _: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        replies = [
            part
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        if len(replies) == 2:
            assert replies[0].outcome == "success" and replies[1].outcome == "failed"
            yield "Done"
        else:
            yield {
                0: DeltaToolCall(
                    name="inspect_file",
                    json_args=json.dumps({"index": len(replies)}),
                    tool_call_id="same",
                )
            }

    toolset: FunctionToolset[object] = FunctionToolset()
    register_tool(
        toolset, "inspect_file", inspect_file, concurrency=ToolConcurrency.INDEPENDENT
    )

    agent = PydanticCodingAgent(
        workbench.history,
        FunctionModel(stream_function=stream),
        lambda _: toolset,
        ListPendingInstructions(workbench.queries.pending_instructions),
        AcknowledgeInstructionDelivery(workbench.runs, workbench.transaction),
        workbench.observations.record,
        submit_tool=workbench.submit_tool,
        list_tools=workbench.list_tools,
        wait_tools=workbench.wait_tools,
        tasks=workbench.tool_tasks,
    )
    assert await workbench.infer(agent, request) == "Done"
    assert executed == [0]
    settlements = [
        e.observed for e in workbench.events if isinstance(e.observed, ToolFinished)
    ]
    assert [(s.call_id, s.outcome) for s in settlements] == [("same", "completed")]
    [reply] = [
        e.observed
        for e in workbench.events
        if isinstance(e.observed, ModelToolResponse)
    ]
    assert reply.call_id == "same" and json.loads(reply.arguments) == {"index": 1}
    assert reply.outcome == "failed" and "already used" in reply.detail
