from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._authorization_service import PublicationAuthorizationService
from .._dto import DecidePublicationRequest


class DecidePublication:
    def __init__(self, approvals: PublicationAuthorizationService) -> None:
        self._approvals = approvals

    def execute(
        self, session_id: str, approval_id: str, request: DecidePublicationRequest
    ) -> None:
        if not self._approvals.decide(
            SessionId(session_id), approval_id, request.decision
        ):
            raise NotFoundError("Publication approval is no longer pending.")
