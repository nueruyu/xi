from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ...domain.run import (
    Instruction,
    InstructionId,
    PublicationProposal,
    PublicationResult,
    Run,
    RunId,
)
from ...domain.session import Session
from ._activity import RunObservation

RecordObservation = Callable[[RunObservation], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class FollowUpInbox:
    pending: Callable[[], Awaitable[list[Instruction]]]
    delivered: Callable[[InstructionId], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RunPublication:
    request: Callable[[PublicationProposal], Awaitable[bool]]
    record: Callable[[PublicationResult], Awaitable[None]]


class CodingAgent(ABC):
    @abstractmethod
    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[RunId],
        record: RecordObservation,
        follow_ups: FollowUpInbox | None = None,
        *,
        publication: RunPublication | None = None,
    ) -> str: ...
