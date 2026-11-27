from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

import pytest
from pydantic_ai.models.test import TestModel as AgentTestModel
from pydantic_ai_harness.step_persistence import SqliteStepStore
from xi_core.application.sessions import RunEvent
from xi_core.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi_core.domain.session import (
    Instruction,
    InstructionId,
    Publication,
    Run,
    RunId,
    Session,
    SessionId,
)
from xi_core.environment import Environment
from xi_core.infrastructure.github import GitHubPullRequests
from xi_core.infrastructure.microsandbox import ActiveWorkspace, MicrosandboxWorkspaces
from xi_core.infrastructure.pydantic_agent import PydanticCodingAgent


@pytest.mark.parametrize(
    ("publication", "tools"),
    [
        ("none", {"shell", "commit"}),
        ("push", {"shell", "commit", "push"}),
        ("pull_request", {"shell", "commit", "push", "create_pull_request"}),
    ],
)
async def test_coding_agent_checkpoints_and_scopes_publication_tools(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    publication: Publication,
    tools: set[str],
) -> None:
    workspaces = MicrosandboxWorkspaces(
        tmp_path / "vms", author_name="xi", author_email="xi@example.test"
    )
    spec = EnvironmentSpec("Testing", "python:3.11", (RepositorySource("example/one"),))
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        spec,
        "Try an agent",
        "2026-01-01T00:00:00Z",
    )

    @asynccontextmanager
    async def open_workspace(_: Session) -> AsyncGenerator[ActiveWorkspace]:
        yield ActiveWorkspace(cast(Environment, object()), {})

    monkeypatch.setattr(workspaces, "open", open_workspace)
    model = AgentTestModel(call_tools=[], custom_output_text="Done")
    path = tmp_path / "history"
    agent = PydanticCodingAgent(workspaces, GitHubPullRequests(), path, model)
    events: list[RunEvent] = []

    async def record(event: RunEvent) -> None:
        events.append(event)

    run = Run.queue(
        RunId("first"),
        session.id,
        Instruction(InstructionId("input-first"), "Run one", session.created_at),
        publication,
    ).start()
    assert await agent.run(session, run, [], record) == "Done"
    requests = model.last_model_request_parameters
    assert requests is not None
    parameters = {
        "shell": {"command", "repository"},
        "commit": {"repository", "message"},
        "push": {"repository"},
        "create_pull_request": {"repository", "title", "body"},
    }
    assert {
        tool.name: set(tool.parameters_json_schema["properties"])
        for tool in requests.function_tools
    } == {name: parameters[name] for name in tools}
    assert any(event.kind == "workspace" for event in events)
    assert {event.run_id for event in events} == {run.id}
    store = SqliteStepStore(database=path / session.id.value / "steps.sqlite3")
    assert await store.latest_snapshot(run_id=run.id.value) is not None

    second = Run.queue(
        RunId("second"),
        session.id,
        Instruction(InstructionId("input-second"), "Run two", session.created_at),
        publication,
    ).start()
    events.clear()
    assert await agent.run(session, second, [run.id], record) == "Done"
    assert {event.run_id for event in events} == {second.id}
    snapshot = await store.latest_snapshot(run_id=second.id.value)
    assert snapshot is not None
    assert "Run one" in repr(snapshot.messages)
    assert "Run two" in repr(snapshot.messages)
    await agent.delete_history(session.id)
    assert not (path / session.id.value).exists()


async def test_agent_records_tool_arguments_results_and_pr_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections.abc import AsyncIterator

    from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart
    from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
    from xi_core.infrastructure.github import PreparedRepository

    source = RepositorySource("example/one")
    spec = EnvironmentSpec("Testing", "python:3.11", (source,))
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        spec,
        "Publishing",
        "2026-01-01T00:00:00Z",
    )
    run = Run.queue(
        RunId("run"),
        session.id,
        Instruction(InstructionId("input-run"), "Open a PR", session.created_at),
        "pull_request",
    ).start()
    repo = PreparedRepository(
        source,
        tmp_path / "origin.git",
        "a" * 40,
        "main",
        "xi/session-session",
        "/workspace/example/one",
    )
    workspace = ActiveWorkspace(cast(Environment, object()), {source.slug: repo})
    runtime = MicrosandboxWorkspaces(
        tmp_path / "vms", author_name="xi", author_email="xi@example.test"
    )
    pr = GitHubPullRequests()

    @asynccontextmanager
    async def open_workspace(_: Session) -> AsyncGenerator[ActiveWorkspace]:
        yield workspace

    async def push(_: ActiveWorkspace, slug: str) -> str:
        assert slug == source.slug
        return "b" * 40

    async def diff(_: ActiveWorkspace, selected: PreparedRepository) -> str:
        assert selected == repo
        return "+code"

    async def create(selected: PreparedRepository, title: str, body: str) -> str:
        assert selected == repo and title == "Change" and body == "Tested"
        return "https://github.com/example/one/pull/1"

    monkeypatch.setattr(runtime, "open", open_workspace)
    monkeypatch.setattr(ActiveWorkspace, "push", push)
    monkeypatch.setattr(ActiveWorkspace, "diff", diff)
    monkeypatch.setattr(pr, "create", create)

    async def stream(
        messages: list[ModelMessage], _: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        if any(
            isinstance(message, ModelRequest)
            and any(isinstance(part, ToolReturnPart) for part in message.parts)
            for message in messages
        ):
            yield "Pull request opened."
        else:
            yield {
                0: DeltaToolCall(
                    name="create_pull_request",
                    json_args='{"repository":"example/one","title":"Change","body":"Tested"}',
                    tool_call_id="publish",
                )
            }

    events: list[RunEvent] = []

    async def record(event: RunEvent) -> None:
        events.append(event)

    agent = PydanticCodingAgent(
        runtime, pr, tmp_path / "history", FunctionModel(stream_function=stream)
    )
    assert await agent.run(session, run, [], record) == "Pull request opened."
    assert any(
        event.kind == "tool_call" and event.detail and "example/one" in event.detail
        for event in events
    )
    assert any(
        event.kind == "tool_result" and event.detail and "/pull/1" in event.detail
        for event in events
    )
    assert any(
        event.kind == "pull_request" and "/pull/1" in event.text for event in events
    )
    assert any(event.kind == "diff" and event.text == "+code" for event in events)


@pytest.mark.parametrize("arrival", ["before_first_request", "during_final_response"])
async def test_coding_agent_delivers_follow_ups_in_the_same_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arrival: str
) -> None:
    from collections.abc import AsyncIterator

    from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel
    from xi_core.application.sessions import FollowUpInbox

    workspaces = MicrosandboxWorkspaces(
        tmp_path / "vms", author_name="xi", author_email="xi@example.test"
    )
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        EnvironmentSpec("Testing", "python:3.11", (RepositorySource("example/one"),)),
        "Steer an agent",
        "2026-01-01T00:00:00Z",
    )
    run = Run.queue(
        RunId("live"),
        session.id,
        Instruction(InstructionId("initial"), "Run one", session.created_at),
        "none",
    ).start()
    messages_to_add = [
        Instruction(InstructionId(f"follow-{i}"), prompt, session.created_at)
        for i, prompt in enumerate(("Keep the public API", "Add tests as well"))
    ]
    inbox = list(messages_to_add) if arrival == "before_first_request" else []
    delivered: list[InstructionId] = []
    requests: list[list[str]] = []

    @asynccontextmanager
    async def open_workspace(_: Session) -> AsyncGenerator[ActiveWorkspace]:
        yield ActiveWorkspace(cast(Environment, object()), {})

    monkeypatch.setattr(workspaces, "open", open_workspace)

    async def stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str]:
        requests.append(
            [
                part.content
                for message in messages
                if isinstance(message, ModelRequest)
                for part in message.parts
                if isinstance(part, UserPromptPart) and isinstance(part.content, str)
            ]
        )
        assert {tool.name for tool in info.function_tools} == {"shell", "commit"}
        if len(requests) == 1 and arrival == "during_final_response":
            inbox.extend(messages_to_add)
            yield "This would otherwise finish."
        else:
            yield "Finished with the follow-up."

    async def pending() -> list[Instruction]:
        return [instruction for instruction in inbox if instruction.id not in delivered]

    async def acknowledge(instruction_id: InstructionId) -> None:
        delivered.append(instruction_id)

    async def record(_: RunEvent) -> None:
        pass

    path = tmp_path / "history"
    agent = PydanticCodingAgent(
        workspaces, GitHubPullRequests(), path, FunctionModel(stream_function=stream)
    )
    output = await agent.run(
        session, run, [], record, FollowUpInbox(pending, acknowledge)
    )
    assert output == "Finished with the follow-up."
    assert delivered == [InstructionId("follow-0"), InstructionId("follow-1")]
    assert len(requests) == (1 if arrival == "before_first_request" else 2)
    assert requests[-1] == ["Run one", "Keep the public API", "Add tests as well"]
    if len(requests) == 2:
        assert requests[0] == ["Run one"]
    snapshot = await SqliteStepStore(
        database=path / session.id.value / "steps.sqlite3"
    ).latest_snapshot(run_id=run.id.value)
    assert snapshot is not None
    assert "Keep the public API" in repr(snapshot.messages)
    assert "Add tests as well" in repr(snapshot.messages)


async def test_cancelling_a_streamed_run_releases_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from collections.abc import AsyncIterator

    from pydantic_ai.messages import ModelMessage
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    workspaces = MicrosandboxWorkspaces(
        tmp_path / "vms", author_name="xi", author_email="xi@example.test"
    )
    session = Session(
        SessionId("session"),
        EnvironmentId("env"),
        EnvironmentSpec("Testing", "python:3.11", (RepositorySource("example/one"),)),
        "Stop an agent",
        "2026-01-01T00:00:00Z",
    )
    run = Run.queue(
        RunId("stop"),
        session.id,
        Instruction(InstructionId("initial"), "Start work", session.created_at),
        "none",
    ).start()
    waiting, stream_closed, workspace_closed = (asyncio.Event() for _ in range(3))

    @asynccontextmanager
    async def open_workspace(_: Session) -> AsyncGenerator[ActiveWorkspace]:
        try:
            yield ActiveWorkspace(cast(Environment, object()), {})
        finally:
            workspace_closed.set()

    monkeypatch.setattr(workspaces, "open", open_workspace)

    async def stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str]:
        try:
            yield "Starting work."
            waiting.set()
            await asyncio.Event().wait()
        finally:
            stream_closed.set()

    async def record(_: RunEvent) -> None:
        pass

    agent = PydanticCodingAgent(
        workspaces,
        GitHubPullRequests(),
        tmp_path / "history",
        FunctionModel(stream_function=stream),
    )
    async with asyncio.timeout(5):
        task = asyncio.create_task(agent.run(session, run, [], record))
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert stream_closed.is_set()
    assert workspace_closed.is_set()
