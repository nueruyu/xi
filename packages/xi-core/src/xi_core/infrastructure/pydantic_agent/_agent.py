from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import AsyncIterable
from dataclasses import dataclass
from pathlib import Path

from pydantic_ai import Agent, ModelRetry, RunContext, UsageLimits
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelMessage,
    ModelResponse,
    PartEndEvent,
    TextPart,
)
from pydantic_ai.models import Model, ModelRequestContext
from pydantic_ai_harness import StepPersistence
from pydantic_ai_harness.step_persistence import SqliteStepStore

from ...application.sessions import CodingAgent, FollowUpInbox, RecordEvent
from ...domain.session import Run, RunEvent, Session
from ...shell import Shell
from ...workspace import Workspace
from ..github import GitHubPullRequests
from ..microsandbox import ActiveWorkspace, MicrosandboxWorkspaces

_instructions = """
You are xi's coding agent. Work in the session's isolated VM.
Use shell to inspect and edit files and verify the requested changes.
Repositories are at /workspace/<owner>/<name>. Use the repository input
when a command concerns a specific repository. Work may span repositories.

Use commit only when the user asks for a commit or publication. Never push
or open a PR through shell. Use only the publication tools when available.
Before publishing, verify changes and commit them on the session branch.
For a pull request, call create_pull_request with a factual title and body;
it also pushes the commit. Never claim unverified tests ran or a PR exists
if the tool did not return its URL. Summarize the result briefly.
"""


class _LiveFollowUps:
    def __init__(self, inbox: FollowUpInbox) -> None:
        self._inbox = inbox
        self._enqueued: dict[str, str] = {}

    async def _enqueue(self, ctx: RunContext[ToolDependencies]) -> None:
        for instruction in await self._inbox.pending():
            if instruction.id not in self._enqueued.values():
                enqueue_id = ctx.enqueue(instruction.prompt)
                if enqueue_id is not None:
                    self._enqueued[enqueue_id] = instruction.id

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_request,
            after_model_request=self._after_request,
        )

    async def _before_request(
        self, ctx: RunContext[ToolDependencies], request: ModelRequestContext
    ) -> ModelRequestContext:
        await self._enqueue(ctx)
        return request

    async def _after_request(
        self,
        ctx: RunContext[ToolDependencies],
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        # A follow-up arriving during the final model call gets a turn too.
        await self._enqueue(ctx)
        return response

    async def delivered(self, enqueue_id: str) -> None:
        instruction_id = self._enqueued.get(enqueue_id)
        if instruction_id is not None:
            await self._inbox.delivered(instruction_id)


@dataclass(frozen=True, slots=True)
class ToolDependencies:
    run: Run
    workspace: ActiveWorkspace
    pull_requests: GitHubPullRequests
    record: RecordEvent
    follow_ups: _LiveFollowUps | None

    async def event(
        self,
        kind: str,
        text: str,
        *,
        detail: str | None = None,
        repo: str | None = None,
    ) -> None:
        await self.record(RunEvent(self.run.id, kind, text, detail, repo))


async def _shell(
    ctx: RunContext[ToolDependencies], command: str, repository: str | None = None
) -> dict[str, str | int]:
    """Execute a shell command only inside the session's VM."""
    deps = ctx.deps
    try:
        path = (
            "/workspace"
            if repository is None
            else deps.workspace.repository(repository).guest_path
        )
        result = await Shell(
            deps.workspace.environment, Workspace(path), timeout=120
        ).execute(command)
    except (ValueError, RuntimeError) as error:
        raise ModelRetry(str(error)) from error
    return {
        "exit_code": result.exit_code,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


async def _commit(
    ctx: RunContext[ToolDependencies], repository: str, message: str
) -> str:
    """Commit the selected repository's changes on this session's branch."""
    deps = ctx.deps
    try:
        sha = await deps.workspace.commit(repository, message)
    except (ValueError, RuntimeError) as error:
        raise ModelRetry(str(error)) from error
    await deps.event("commit", sha, detail=message, repo=repository)
    return sha


async def _push(ctx: RunContext[ToolDependencies], repository: str) -> str:
    """Push committed changes to this session's branch on GitHub."""
    deps = ctx.deps
    if deps.run.initial_instruction.publication == "none":
        raise ModelRetry("The user did not authorize a push.")
    try:
        sha = await deps.workspace.push(repository)
    except (ValueError, RuntimeError) as error:
        raise ModelRetry(str(error)) from error
    await deps.event("pushed", sha, repo=repository)
    return sha


async def _create_pull_request(
    ctx: RunContext[ToolDependencies], repository: str, title: str, body: str
) -> str:
    """Push committed changes and create or retrieve the session's pull request."""
    deps = ctx.deps
    if deps.run.initial_instruction.publication != "pull_request":
        raise ModelRetry("The user did not authorize a pull request.")
    try:
        repo = deps.workspace.repository(repository)
        sha = await deps.workspace.push(repository)
        await deps.event("pushed", sha, repo=repository)
        url = await deps.pull_requests.create(repo, title, body)
    except (ValueError, RuntimeError) as error:
        raise ModelRetry(str(error)) from error
    await deps.event("pull_request", url, detail=title, repo=repository)
    return url


async def _record_events(
    ctx: RunContext[ToolDependencies], events: AsyncIterable[AgentStreamEvent]
) -> None:
    async for event in events:
        if isinstance(event, EnqueuedMessagesEvent):
            if ctx.deps.follow_ups is not None:
                await ctx.deps.follow_ups.delivered(event.enqueue_id)
        elif isinstance(event, FunctionToolCallEvent):
            detail = json.dumps(event.part.args, ensure_ascii=False, default=str)
            await ctx.deps.event("tool_call", event.part.tool_name, detail=detail)
        elif isinstance(event, FunctionToolResultEvent):
            detail = str(event.part.content)
            await ctx.deps.event(
                "tool_result", event.part.tool_name, detail=detail[:120_000]
            )
        elif isinstance(event, PartEndEvent) and isinstance(event.part, TextPart):
            if event.part.content.strip():
                await ctx.deps.event("text", event.part.content)


async def _history(
    store: SqliteStepStore, previous_run_ids: list[str]
) -> list[ModelMessage] | None:
    for run_id in previous_run_ids:
        snapshot = await store.latest_snapshot(run_id=run_id)
        if snapshot is not None:
            return list(snapshot.messages)
    return None


class PydanticCodingAgent(CodingAgent):
    def __init__(
        self,
        workspaces: MicrosandboxWorkspaces,
        pull_requests: GitHubPullRequests,
        history_root: Path,
        model: str | Model,
    ) -> None:
        self._workspaces = workspaces
        self._pull_requests = pull_requests
        self._history_root = history_root
        self._model = model

    async def delete_history(self, conversation_id: str) -> None:
        path = self._history_root / conversation_id
        if path.exists():
            await asyncio.to_thread(shutil.rmtree, path)

    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[str],
        record: RecordEvent,
        follow_ups: FollowUpInbox | None = None,
    ) -> str:
        directory = self._history_root / session.id
        directory.mkdir(parents=True, exist_ok=True)
        store = SqliteStepStore(database=directory / "steps.sqlite3")
        history = await _history(store, previous_run_ids)
        live = None if follow_ups is None else _LiveFollowUps(follow_ups)
        agent = Agent[ToolDependencies, str](
            self._model,
            deps_type=ToolDependencies,
            instructions=_instructions,
            name="xi_coding",
            capabilities=[
                StepPersistence(store=store),
                *([live.hooks()] if live else []),
            ],
            defer_model_check=True,
            max_concurrency=1,
        )
        agent.tool(name="shell", sequential=True)(_shell)
        agent.tool(name="commit", sequential=True)(_commit)
        if run.initial_instruction.publication != "none":
            agent.tool(name="push", sequential=True)(_push)
        if run.initial_instruction.publication == "pull_request":
            agent.tool(name="create_pull_request", sequential=True)(
                _create_pull_request
            )

        await record(RunEvent(run.id, "workspace", "Opening the session workspace."))
        async with self._workspaces.open(session) as workspace:
            deps = ToolDependencies(run, workspace, self._pull_requests, record, live)
            await deps.event("workspace", "Repositories are ready.")
            names = ", ".join(workspace.repositories)
            try:
                result = await agent.run(
                    run.initial_instruction.prompt,
                    conversation_id=session.id,
                    run_id=run.id,
                    message_history=history,
                    deps=deps,
                    event_stream_handler=_record_events,
                    instructions=f"Session repositories: {names}. Publication authority: {run.initial_instruction.publication}.",
                    usage_limits=UsageLimits(request_limit=60, tool_calls_limit=200),
                )
            finally:
                for repo in workspace.repositories.values():
                    try:
                        diff = await workspace.diff(repo)
                    except (RuntimeError, ValueError) as error:
                        await deps.event(
                            "diff_unavailable", str(error), repo=repo.source.slug
                        )
                    else:
                        await deps.event("diff", diff, repo=repo.source.slug)
            return result.output
