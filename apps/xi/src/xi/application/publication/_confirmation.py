from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from ...domain.publication import PublicationProposal
from ...domain.run import RunId
from ...domain.session import SessionId

ApprovalDecision = Literal["once", "session", "deny"]


@dataclass(frozen=True, slots=True)
class PublicationConfirmation:
    id: str
    session_id: SessionId
    run_id: RunId
    proposal: PublicationProposal
    can_grant: bool = True


class PublicationConfirmationInbox(ABC):
    @abstractmethod
    async def wait_for_decision(
        self, request: PublicationConfirmation
    ) -> ApprovalDecision: ...

    @abstractmethod
    def pending(self, session_id: SessionId) -> tuple[PublicationConfirmation, ...]: ...

    @abstractmethod
    def respond(
        self, session_id: SessionId, request_id: str, decision: ApprovalDecision
    ) -> PublicationConfirmation | None: ...
