from fastapi import APIRouter
from fastapi.responses import Response

from ....application import publication
from ....composition import AppContainer


def publication_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["publication"])

    @router.get("/{session_id}/publication-approvals")
    async def publication_approvals(
        session_id: str,
    ) -> publication.PublicationApprovalsDTO:
        return await container.get_publication_approvals.execute(session_id)

    @router.get("/{session_id}/publication-approvals/{approval_id}/diff")
    async def publication_diff(
        session_id: str, approval_id: str
    ) -> publication.PublicationDiffDTO:
        return await container.get_publication_diff.execute(session_id, approval_id)

    @router.post("/{session_id}/publication-approvals/revoke", status_code=204)
    async def revoke_publication(
        session_id: str, request: publication.PublicationScopeDTO
    ) -> Response:
        await container.revoke_publication.execute(session_id, request)
        return Response(status_code=204)

    @router.post("/{session_id}/managed-targets", status_code=204)
    async def set_managed_target(
        session_id: str, request: publication.SetManagedTargetRequest
    ) -> Response:
        await container.set_managed_target.execute(session_id, request)
        return Response(status_code=204)

    @router.post("/{session_id}/publication-approvals/{approval_id}", status_code=204)
    async def decide_publication(
        session_id: str, approval_id: str, request: publication.DecidePublicationRequest
    ) -> Response:
        container.decide_publication.execute(session_id, approval_id, request)
        return Response(status_code=204)

    return router
