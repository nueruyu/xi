from ....domain.run import (
    Instruction,
    InstructionId,
    PublicationProposal,
    PublicationResult,
    Run,
    RunId,
    RunRepository,
)
from ... import TransactionScope
from .._activity import RunObservation
from .._approvals import PublicationApprovals
from .._ports import CodingAgent, FollowUpInbox, RecordObservation, RunPublication
from .._publication_results import PublicationResults
from .begin_next_run import StartedRun


class PerformRun:
    def __init__(
        self,
        runs: RunRepository,
        agent: CodingAgent,
        record_observation: RecordObservation,
        approvals: PublicationApprovals,
        publication_results: PublicationResults,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._agent = agent
        self._record_observation = record_observation
        self._approvals = approvals
        self._publication_results = publication_results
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
            if not await self._approvals.request(session.id, run.id, proposal):
                return False
            return not (await self._current(run.id)).stop_requested

        async def record_publication(result: PublicationResult) -> None:
            async with self._transaction_scope():
                await self._publication_results.record(result)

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
