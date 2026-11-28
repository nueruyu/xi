import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

from ....domain.publication import (
    PublicationProposal,
    PublishedCommit,
    PublishedPullRequest,
    PullRequestProposal,
    PushProposal,
)
from ....domain.run import Run, RunId, RunRepository
from ... import TransactionScope
from .._authorization_service import PublicationAuthorizationService
from .._gateway import PublicationGateway
from .._record import RecordPublication

_T = TypeVar("_T")


async def _finish_external_write(operation: Coroutine[Any, Any, _T]) -> _T:
    task = asyncio.create_task(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # A started external write must settle and be recorded before releasing the workspace.
        await task
        raise


class PublishChanges:
    def __init__(
        self,
        runs: RunRepository,
        gateway: PublicationGateway,
        authorization: PublicationAuthorizationService,
        record: RecordPublication,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._gateway = gateway
        self._authorization = authorization
        self._record = record
        self._transaction_scope = transaction_scope

    async def push(self, run_id: RunId, repository: str) -> str | None:
        run = await self._running(run_id)
        candidate = await self._gateway.candidate(run.id, repository)
        proposal = PushProposal(candidate.target, candidate.commit)
        if not await self._approve(run, proposal):
            return None
        return await _finish_external_write(self._push(run.id, proposal))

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
            await _finish_external_write(self._push(run.id, push))
        if not await self._approve(run, proposal):
            return None
        commit = candidate.commit
        return await _finish_external_write(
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
            await self._record(PublishedCommit(run_id, proposal.target, commit))
        return commit

    async def _open_pull_request(
        self, run_id: RunId, proposal: PullRequestProposal, commit: str
    ) -> str:
        pull_request = await self._gateway.open_pull_request(run_id, proposal)
        async with self._transaction_scope():
            await self._record(
                PublishedPullRequest(
                    run_id,
                    proposal.target,
                    commit,
                    pull_request.url,
                    pull_request.title,
                )
            )
        return pull_request.url
