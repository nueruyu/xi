from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

import pytest
from pydantic_ai.models.test import TestModel as AgentTestModel
from pydantic_ai_harness.step_persistence import SqliteStepStore
from xi_core.domain.environment import EnvironmentSpec, RepositorySource
from xi_core.domain.session import Instruction, Publication, Run, RunEvent, Session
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
    session = Session("session", "env", spec, "Try an agent", "2026-01-01T00:00:00Z")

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

    run = Run(
        "first",
        Instruction(
            "input-first", session.id, "Run one", publication, session.created_at
        ),
        "running",
        session.created_at,
    )
    assert await agent.run(session, run, [], record) == "Done"
    requests = model.last_model_request_parameters
    assert requests is not None
    assert {tool.name for tool in requests.function_tools} == tools
    assert all(
        "credential" not in str(tool.parameters_json_schema)
        for tool in requests.function_tools
    )
    assert any(event.kind == "workspace" for event in events)
    store = SqliteStepStore(database=path / session.id / "steps.sqlite3")
    assert await store.latest_snapshot(run_id=run.id) is not None

    second = Run(
        "second",
        Instruction(
            "input-second", session.id, "Run two", publication, session.created_at
        ),
        "running",
        session.created_at,
    )
    assert await agent.run(session, second, [run.id], record) == "Done"
    snapshot = await store.latest_snapshot(run_id=second.id)
    assert snapshot is not None
    assert "Run one" in repr(snapshot.messages)
    assert "Run two" in repr(snapshot.messages)
    await agent.delete_history(session.id)
    assert not (path / session.id).exists()


async def test_agent_records_tool_arguments_results_and_pr_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections.abc import AsyncIterator

    from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart
    from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
    from xi_core.infrastructure.github import PreparedRepository

    source = RepositorySource("example/one")
    spec = EnvironmentSpec("Testing", "python:3.11", (source,))
    session = Session("session", "env", spec, "Publishing", "2026-01-01T00:00:00Z")
    run = Run(
        "run",
        Instruction(
            "input-run", session.id, "Open a PR", "pull_request", session.created_at
        ),
        "running",
        session.created_at,
    )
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
