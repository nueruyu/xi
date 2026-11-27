from fastapi import APIRouter
from fastapi.responses import Response
from xi_core.application import run

from .._composition import AppContainer


def run_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["runs"])

    @router.post("/{session_id}/messages", status_code=202)
    async def send_message(
        session_id: str,
        request: run.SendMessageRequest,
    ) -> run.SendMessageResponse:
        return await container.send_message.execute(session_id, request)

    @router.post("/{session_id}/runs/{run_id}/follow-ups", status_code=202)
    async def send_follow_up(
        session_id: str, run_id: str, request: run.SendFollowUpRequest
    ) -> Response:
        await container.send_follow_up.execute(session_id, run_id, request)
        return Response(status_code=202)

    @router.post("/{session_id}/runs/{run_id}/stop", status_code=202)
    async def stop_run(session_id: str, run_id: str) -> Response:
        await container.stop_run.execute(session_id, run_id)
        return Response(status_code=202)

    @router.get("/{session_id}/publication-approvals")
    async def publication_approvals(session_id: str) -> run.PublicationApprovalsDTO:
        return await container.get_publication_approvals.execute(session_id)

    @router.post("/{session_id}/publication-approvals/revoke", status_code=204)
    async def revoke_publication(
        session_id: str, request: run.PublicationScopeDTO
    ) -> Response:
        await container.revoke_publication.execute(session_id, request)
        return Response(status_code=204)

    @router.post("/{session_id}/publication-approvals/{approval_id}", status_code=204)
    async def decide_publication(
        session_id: str, approval_id: str, request: run.DecidePublicationRequest
    ) -> Response:
        container.decide_publication.execute(session_id, approval_id, request)
        return Response(status_code=204)

    return router
