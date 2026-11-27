from ....domain.publication import PublicationProposal, PublishedEffect
from ....domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    RunRepository,
)
from ... import TransactionScope
from ...publication import PublicationAuthorizationService, RecordPublication
from .._observations import RecordObservation, RunObservation
from .._ports import CodingAgent, FollowUpInbox, RunPublication
from .begin_next_run import StartedRun


class PerformRun:
    def __init__(
        self,
        runs: RunRepository,
        agent: CodingAgent,
        record_observation: RecordObservation,
        authorization: PublicationAuthorizationService,
        record_publication: RecordPublication,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._agent = agent
        self._record_observation = record_observation
        self._authorization = authorization
        self._record_publication = record_publication
        self._transaction_scope = transaction_scope

    async def execute(self, started: StartedRun) -> str | None:
        run, session = started.run, started.session
        if (await self._current(run.id)).stop_requested:
            return None

        async def observe(observation: RunObservation) -> None:
            async with self._transaction_scope():
                await self._record_observation(observation)

        async def pending() -> list[Instruction]:
            return (await self._current(run.id)).pending_instructions()

        async def delivered(instruction_id: InstructionId) -> None:
            async with self._transaction_scope():
                current = await self._current(run.id)
                updated = current.record_delivery(instruction_id)
                if updated is not current:
                    await self._runs.save(updated)

        async def request_publication(proposal: PublicationProposal) -> bool:
            if not await self._authorization.authorize(session.id, run.id, proposal):
                return False
            return not (await self._current(run.id)).stop_requested

        async def record_publication(effect: PublishedEffect) -> None:
            async with self._transaction_scope():
                await self._record_publication(effect)

        return await self._agent.run(
            session,
            run,
            await self._runs.previous(run),
            observe,
            FollowUpInbox(pending, delivered),
            publication=RunPublication(request_publication, record_publication),
        )

    async def _current(self, run_id: RunId) -> Run:
        run = await self._runs.get(run_id)
        if run is None:
            raise RuntimeError("An executing run must still exist.")
        return run
