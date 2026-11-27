import asyncio
import shutil
from collections.abc import AsyncIterable
from pathlib import Path

from pydantic_ai import Agent, RunContext, UsageLimits
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    AgentStreamEvent,
    ModelMessage,
    ModelResponse,
)
from pydantic_ai.models import Model, ModelRequestContext
from pydantic_ai_harness import StepPersistence
from pydantic_ai_harness.step_persistence import SqliteStepStore

from ...application.sessions import CodingAgent, FollowUpInbox, RecordEvent
from ...domain.session import InstructionId, Run, RunId, Session, SessionId
from ..github import GitHubPullRequests
from ..microsandbox import MicrosandboxWorkspaces
from ._activity import RunActivity
from ._tools import CodingTools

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
        self._enqueued: dict[str, InstructionId] = {}

    async def _enqueue(self, ctx: RunContext) -> None:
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
        self, ctx: RunContext, request: ModelRequestContext
    ) -> ModelRequestContext:
        await self._enqueue(ctx)
        return request

    async def _after_request(
        self,
        ctx: RunContext,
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


async def _history(
    store: SqliteStepStore, previous_run_ids: list[RunId]
) -> list[ModelMessage] | None:
    for run_id in previous_run_ids:
        snapshot = await store.latest_snapshot(run_id=run_id.value)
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

    async def delete_history(self, conversation_id: SessionId) -> None:
        path = self._history_root / conversation_id.value
        if path.exists():
            await asyncio.to_thread(shutil.rmtree, path)

    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[RunId],
        record: RecordEvent,
        follow_ups: FollowUpInbox | None = None,
    ) -> str:
        directory = self._history_root / session.id.value
        directory.mkdir(parents=True, exist_ok=True)
        store = SqliteStepStore(database=directory / "steps.sqlite3")
        history = await _history(store, previous_run_ids)
        live = None if follow_ups is None else _LiveFollowUps(follow_ups)
        activity = RunActivity(run.id, record)

        async def stream_handler(
            _context: RunContext, events: AsyncIterable[AgentStreamEvent]
        ) -> None:
            await activity.record_stream(
                events, delivered=None if live is None else live.delivered
            )

        await activity.write("workspace", "Opening the session workspace.")
        async with self._workspaces.open(session) as workspace:
            tools = CodingTools(workspace, run, self._pull_requests, activity)
            agent = Agent(
                self._model,
                instructions=_instructions,
                name="xi_coding",
                capabilities=[
                    StepPersistence(store=store),
                    *([live.hooks()] if live else []),
                ],
                defer_model_check=True,
                max_concurrency=1,
            )
            agent.tool_plain(name="shell", sequential=True)(tools.shell)
            agent.tool_plain(name="commit", sequential=True)(tools.commit)
            if run.can_push:
                agent.tool_plain(name="push", sequential=True)(tools.push)
            if run.can_open_pull_request:
                agent.tool_plain(name="create_pull_request", sequential=True)(
                    tools.create_pull_request
                )

            await activity.write("workspace", "Repositories are ready.")
            names = ", ".join(workspace.repositories)
            try:
                result = await agent.run(
                    run.initial_instruction.prompt,
                    conversation_id=session.id.value,
                    run_id=run.id.value,
                    message_history=history,
                    event_stream_handler=stream_handler,
                    instructions=f"Session repositories: {names}. Publication authority: {run.publication}.",
                    usage_limits=UsageLimits(request_limit=60, tool_calls_limit=200),
                )
            finally:
                for repo in workspace.repositories.values():
                    try:
                        diff = await workspace.diff(repo)
                    except (RuntimeError, ValueError) as error:
                        await activity.write(
                            "diff_unavailable", str(error), repo=repo.source.slug
                        )
                    else:
                        await activity.write("diff", diff, repo=repo.source.slug)
            return result.output
