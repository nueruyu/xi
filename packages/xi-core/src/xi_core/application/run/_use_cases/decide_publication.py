from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._approval_dto import DecidePublicationRequest
from .._approvals import PublicationApprovals


class DecidePublication:
    def __init__(self, approvals: PublicationApprovals) -> None:
        self._approvals = approvals

    def execute(
        self, session_id: str, approval_id: str, request: DecidePublicationRequest
    ) -> None:
        if not self._approvals.decide(
            SessionId(session_id), approval_id, request.decision
        ):
            raise NotFoundError("Publication approval is no longer pending.")
