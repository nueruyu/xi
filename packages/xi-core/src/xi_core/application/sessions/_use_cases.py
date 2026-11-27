from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from ...domain.environment import EnvironmentRepository
from ...domain.session import (
    Instruction,
    Publication,
    Run,
    RunEvent,
    RunRepository,
    RunStatus,
    Session,
    SessionRepository,
)
from .. import ConflictError, NotFoundError, TransactionScope
from ._active_runs import ActiveRunTasks
from ._dto import (
    CreateSessionRequest,
    CreateSessionResponse,
    GetSessionResponse,
    ListSessionEventsResponse,
    ListSessionsResponse,
    RunDTO,
    RunEventDTO,
    SendFollowUpRequest,
    SendMessageRequest,
    SendMessageResponse,
    SessionDTO,
)
from ._ports import CodingAgent, FollowUpInbox, SessionWorkspaces
from ._queries import SessionQueries

_logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _session_dto(session: Session) -> SessionDTO:
    return SessionDTO(
        id=session.id,
        environment_id=session.environment_id,
        environment_name=session.environment.name,
        repositories=[repo.slug for repo in session.environment.repositories],
        title=session.title,
        created_at=session.created_at,
        deleting=session.deleting,
    )


def _run_dto(run: Run) -> RunDTO:
    return RunDTO(
        id=run.id,
        prompt=run.initial_instruction.prompt,
        publication=run.initial_instruction.publication,
        status=run.status,
        created_at=run.created_at,
    )


def _event_dto(event: RunEvent) -> RunEventDTO:
    return RunEventDTO(
        id=event.id,
        run_id=event.run_id,
        kind=event.kind,
        text=event.text,
        detail=event.detail,
        repository=event.repository,
    )


def _publication(request: SendMessageRequest) -> Publication:
    if "publication" in request.model_fields_set:
        return request.publication
    # Natural-language authority is deliberately limited to an explicit whole request.
    action = "".join(request.prompt.strip().lower().rstrip(".!\u3002\uff01").split())
    if action in {
        "pr\u4f5c\u6210",
        "pr\u307e\u3067\u4f5c\u3063\u3066",
        "pr\u3092\u4f5c\u6210\u3057\u3066",
        "openapullrequest",
        "createapr",
    }:
        return "pull_request"
    if action in {
        "push",
        "push\u3057\u3066",
        "\u30b3\u30df\u30c3\u30c8\u3057\u3066push\u3057\u3066",
        "commitandpush",
    }:
        return "push"
    return "none"


class CreateSession:
    def __init__(
        self,
        environments: EnvironmentRepository,
        sessions: SessionRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._environments = environments
        self._sessions = sessions
        self._transaction_scope = transaction_scope

    async def execute(self, request: CreateSessionRequest) -> CreateSessionResponse:
        async with self._transaction_scope():
            environment = await self._environments.get(request.environment_id)
            if environment is None:
                raise NotFoundError("Environment not found.")
            session = Session(
                uuid4().hex,
                environment.id,
                environment.spec,
                request.title.strip() or "New session",
                _now(),
            )
            await self._sessions.add(session)
        return CreateSessionResponse(session=_session_dto(session))


class ListSessions:
    def __init__(self, queries: SessionQueries) -> None:
        self._queries = queries

    async def execute(self) -> ListSessionsResponse:
        return ListSessionsResponse(
            sessions=[
                _session_dto(session) for session in await self._queries.list_sessions()
            ]
        )


class GetSession:
    def __init__(self, queries: SessionQueries) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> GetSessionResponse:
        detail = await self._queries.detail(session_id)
        if detail is None:
            raise NotFoundError("Session not found.")
        return GetSessionResponse(
            session=_session_dto(detail.session),
            runs=[_run_dto(run) for run in detail.runs],
            events=[_event_dto(event) for event in detail.events],
        )


class ListSessionEvents:
    def __init__(self, queries: SessionQueries, sessions: SessionRepository) -> None:
        self._queries = queries
        self._sessions = sessions

    async def execute(self, session_id: str, cursor: int) -> ListSessionEventsResponse:
        if await self._sessions.get(session_id) is None:
            raise NotFoundError("Session not found.")
        events = await self._queries.events_after(session_id, cursor)
        return ListSessionEventsResponse(events=[_event_dto(event) for event in events])


class SendMessage:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, request: SendMessageRequest
    ) -> SendMessageResponse:
        prompt = request.prompt.strip()
        if not prompt:
            raise ValueError("Enter a message.")
        async with self._transaction_scope():
            session = await self._sessions.get(session_id)
            if session is None:
                raise NotFoundError("Session not found.")
            if session.deleting:
                raise ConflictError("The session is deleting.")
            accepted_at = _now()
            instruction = Instruction(
                uuid4().hex, session_id, prompt, _publication(request), accepted_at
            )
            run = Run(uuid4().hex, instruction, "queued", accepted_at)
            await self._sessions.add_instruction(instruction)
            await self._runs.add(run)
            await self._runs.append(RunEvent(run.id, "queued", "Instruction queued."))
        return SendMessageResponse(run=_run_dto(run))


async def _session_run(runs: RunRepository, session_id: str, run_id: str) -> Run:
    run = await runs.get(run_id)
    if run is None or run.session_id != session_id:
        raise NotFoundError("Run not found in this session.")
    return run


class SendFollowUp:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, run_id: str, request: SendFollowUpRequest
    ) -> None:
        prompt = request.prompt.strip()
        if not prompt:
            raise ValueError("Enter a follow-up instruction.")
        async with self._transaction_scope():
            run = await _session_run(self._runs, session_id, run_id)
            if run.status != "running":
                raise ConflictError("This run no longer accepts live instructions.")
            instruction = Instruction(uuid4().hex, session_id, prompt, "none", _now())
            await self._sessions.add_instruction(instruction)
            await self._runs.add_follow_up(run.id, instruction.id)
            await self._runs.append(
                RunEvent(run.id, "follow_up_accepted", prompt, detail=instruction.id)
            )


class StopRun:
    def __init__(
        self,
        runs: RunRepository,
        active_runs: ActiveRunTasks,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._active_runs = active_runs
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str, run_id: str) -> None:
        async with self._transaction_scope():
            run = await _session_run(self._runs, session_id, run_id)
            if run.status == "running":
                await self._runs.update_status(run.id, "stopping")
                await self._runs.append(RunEvent(run.id, "stopping", "Stop requested."))
            elif run.status not in {"stopping", "stopped"}:
                raise ConflictError("This run is not running.")
        self._active_runs.cancel(run.id)


class DeleteSession:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        workspaces: SessionWorkspaces,
        agent: CodingAgent,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._workspaces = workspaces
        self._agent = agent
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str) -> None:
        async with self._transaction_scope():
            session = await self._sessions.get(session_id)
            if session is None:
                raise NotFoundError("Session not found.")
            if await self._runs.has_active(session_id):
                raise ConflictError(
                    "Wait for the active run to finish before deleting."
                )
            await self._sessions.mark_deleting(session_id)

        await self._workspaces.delete(session)
        await self._agent.delete_history(session_id)

        async with self._transaction_scope():
            await self._sessions.delete(session_id)


class RecoverInterruptedRuns:
    def __init__(
        self, runs: RunRepository, transaction_scope: TransactionScope
    ) -> None:
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(self) -> None:
        async with self._transaction_scope():
            for run in await self._runs.executing():
                await self._runs.update_status(run.id, "interrupted")
                await self._runs.append(
                    RunEvent(
                        run.id,
                        "interrupted",
                        "The previous process stopped during this run.",
                    )
                )


class ExecuteNextRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        agent: CodingAgent,
        active_runs: ActiveRunTasks,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._agent = agent
        self._active_runs = active_runs
        self._transaction_scope = transaction_scope

    async def execute(self) -> bool:
        async with self._transaction_scope():
            queued = await self._runs.next_queued()
            if queued is None:
                return False
            session = await self._sessions.get(queued.session_id)
            if session is None:
                raise RuntimeError("Queued run has no session.")
            await self._runs.update_status(queued.id, "running")
            await self._runs.append(RunEvent(queued.id, "started", "Agent started."))

        run = replace(queued, status="running")

        async def record(event: RunEvent) -> None:
            async with self._transaction_scope():
                await self._runs.append(event)

        async def pending() -> list[Instruction]:
            return await self._runs.pending_follow_ups(run.id)

        async def delivered(instruction_id: str) -> None:
            async with self._transaction_scope():
                if await self._runs.mark_follow_up_delivered(run.id, instruction_id):
                    await self._runs.append(
                        RunEvent(run.id, "follow_up_delivered", detail=instruction_id)
                    )

        async def process() -> str:
            # A stop may have committed before the child was registered.
            current = await _session_run(self._runs, session.id, run.id)
            if current.status == "stopping":
                raise asyncio.CancelledError
            return await self._agent.run(
                session,
                run,
                await self._runs.previous(run),
                record,
                FollowUpInbox(pending, delivered),
            )

        try:
            result = await self._active_runs.execute(run.id, process)
        except asyncio.CancelledError:
            await self._finish(run, "interrupted", "The worker was interrupted.")
            worker = asyncio.current_task()
            if worker is not None and worker.cancelling():
                raise
        except Exception as error:
            _logger.exception("Run %s failed", run.id)
            await self._finish(run, "failed", str(error))
        else:
            await self._finish(run, "completed", result)
        return True

    async def _finish(self, run: Run, status: RunStatus, text: str) -> None:
        async with self._transaction_scope():
            current = await _session_run(self._runs, run.session_id, run.id)
            if current.status == "stopping" and status != "failed":
                status, text = "stopped", "Run stopped. Workspace changes were kept."
            await self._runs.update_status(run.id, status)
            await self._runs.append(RunEvent(run.id, status, text))
