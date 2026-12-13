from ....domain.session import SessionId
from .._authorization_service import PublicationAuthorizationService
from .._dto import SetManagedTargetRequest
from .._managed_target_service import ManagedTargetService


class SetManagedTarget:
    def __init__(
        self, targets: ManagedTargetService, approvals: PublicationAuthorizationService
    ) -> None:
        self._targets = targets
        self._approvals = approvals

    async def execute(self, session_id: str, request: SetManagedTargetRequest) -> None:
        identifier = SessionId(session_id)
        target = request.target()
        await self._targets.set(identifier, target, managed=request.managed)
        if not request.managed:
            self._approvals.revoke_target(identifier, target)
