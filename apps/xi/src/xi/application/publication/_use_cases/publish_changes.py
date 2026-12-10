from ....domain.publication import (
    PublicationProposal,
    PublishedCommit,
    PublishedEffect,
    PublishedPullRequest,
    PullRequestProposal,
    PushProposal,
)
from ....domain.run import Run, RunId, RunRepository
from ....domain.session import SessionRepository
from ... import HistoryRecorder, TransactionScope
from ..._cancellation import complete_before_cancellation
from .._authorization_service import PublicationAuthorizationService
from .._gateway import PublicationGateway
from .._record import RecordPublication


class PublishChanges:
    def __init__(
        self,
        runs: RunRepository,
        gateway: PublicationGateway,
        authorization: PublicationAuthorizationService,
        record: RecordPublication,
        transaction_scope: TransactionScope,
        sessions: SessionRepository,
        history: HistoryRecorder,
    ) -> None:
        self._runs = runs
        self._sessions = sessions
        self._gateway = gateway
        self._authorization = authorization
        self._record = record
        self._history = history
        self._transaction_scope = transaction_scope

    async def push(self, run_id: RunId, repository: str) -> str | None:
        run = await self._running(run_id)
        candidate = await self._gateway.candidate(run.id, repository)
        proposal = PushProposal(candidate.target, candidate.commit)
        if not await self._approve(run, proposal):
            return None
        return await complete_before_cancellation(self._push(run.id, proposal))

    async def open_pull_request(
        self, run_id: RunId, repository: str, title: str, body: str
    ) -> str | None:
        title = title.strip()
        if not title:
            raise ValueError("A pull request title is required.")
        run = await self._running(run_id)
        candidate = await self._gateway.candidate(run.id, repository)
        proposal = PullRequestProposal(
            candidate.target, candidate.commit, candidate.base_branch, title, body
        )
        if not candidate.already_pushed:
            push = PushProposal(candidate.target, candidate.commit)
            if not await self._approve(run, push):
                return None
            await complete_before_cancellation(self._push(run.id, push))
        if not await self._approve(run, proposal):
            return None
        commit = candidate.commit
        return await complete_before_cancellation(
            self._open_pull_request(run.id, proposal, commit)
        )

    async def _approve(self, run: Run, proposal: PublicationProposal) -> bool:
        await self._running(run.id)
        if not await self._authorization.authorize(run.session_id, run.id, proposal):
            return False
        await self._running(run.id)
        return True

    async def _running(self, run_id: RunId) -> Run:
        run = await self._runs.get(run_id)
        if run is None or run.status != "running":
            raise RuntimeError("Publication requires a running execution.")
        return run

    async def _push(self, run_id: RunId, proposal: PublicationProposal) -> str:
        commit = await self._gateway.push(run_id, proposal)
        async with self._transaction_scope():
            await self._record_effect(
                PublishedCommit(run_id, proposal.target, commit)
            )
            await self._record_activity(run_id)
        return commit

    async def _open_pull_request(
        self, run_id: RunId, proposal: PullRequestProposal, commit: str
    ) -> str:
        pull_request = await self._gateway.open_pull_request(run_id, proposal)
        async with self._transaction_scope():
            await self._record_effect(
                PublishedPullRequest(
                    run_id,
                    proposal.target,
                    commit,
                    pull_request.url,
                    pull_request.title,
                )
            )
            await self._record_activity(run_id)
        return pull_request.url

    async def _record_effect(self, effect: PublishedEffect) -> None:
        await self._record(effect)
        if isinstance(effect, PublishedPullRequest):
            kind, text, detail = "pull_request", effect.url, effect.title
        else:
            kind, text, detail = "pushed", effect.commit, None
        await self._history.record(
            effect.run_id, kind, text, detail, repository=effect.target.repository
        )

    async def _record_activity(self, run_id: RunId) -> None:
        session = await self._sessions.get_for_run(run_id)
        if session is None:
            raise RuntimeError("A published run must belong to a session.")
        await self._sessions.save(session.record_activity())
