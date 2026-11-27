from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ...domain.publication import PublicationProposal
from ...domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
)
from ...domain.session import Session
from ..publication import RecordPublication
from ._observations import RecordObservation


@dataclass(frozen=True, slots=True)
class FollowUpInbox:
    pending: Callable[[], Awaitable[list[Instruction]]]
    delivered: Callable[[InstructionId], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RunPublication:
    request: Callable[[PublicationProposal], Awaitable[bool]]
    record: RecordPublication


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
