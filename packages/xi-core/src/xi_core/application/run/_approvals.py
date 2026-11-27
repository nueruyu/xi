from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from ...domain.run import PublicationProposal, PublicationScope, RunId
from ...domain.session import SessionId

ApprovalDecision = Literal["once", "session", "deny"]


@dataclass(frozen=True, slots=True)
class PendingPublication:
    id: str
    run_id: RunId
    proposal: PublicationProposal


@dataclass(frozen=True, slots=True)
class PublicationApprovalState:
    pending: tuple[PendingPublication, ...]
    grants: tuple[PublicationScope, ...]


class PublicationApprovals(ABC):
    @abstractmethod
    async def request(
        self, session_id: SessionId, run_id: RunId, proposal: PublicationProposal
    ) -> bool: ...

    @abstractmethod
    def state(self, session_id: SessionId) -> PublicationApprovalState: ...

    @abstractmethod
    def decide(
        self, session_id: SessionId, approval_id: str, decision: ApprovalDecision
    ) -> bool: ...

    @abstractmethod
    def revoke(self, session_id: SessionId, scope: PublicationScope) -> None: ...

    @abstractmethod
    def clear_session(self, session_id: SessionId) -> None: ...
