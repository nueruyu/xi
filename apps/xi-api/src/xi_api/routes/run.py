from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response
from xi_core.application import run

from .._composition import AppContainer
from ._event_id import MAX_EVENT_ID


def run_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["runs"])

    @router.get("/{session_id}/runs")
    async def list_session_runs(
        session_id: str,
        after: Annotated[int | None, Query(ge=0, le=MAX_EVENT_ID)] = None,
    ) -> run.ListSessionRunsResponse:
        return await container.list_session_runs.execute(session_id, after)

    @router.get("/{session_id}/runs/{run_id}")
    async def get_session_run(session_id: str, run_id: str) -> run.RunDTO:
        return await container.get_session_run.execute(session_id, run_id)

    @router.post("/{session_id}/messages", status_code=202)
    async def send_message(
        session_id: str,
        request: run.SendMessageRequest,
    ) -> run.SendMessageResponse:
        return await container.send_message.execute(session_id, request)

    @router.post(
        "/{session_id}/runs/{run_id}/follow-ups",
        status_code=202,
        response_class=Response,
    )
    async def send_follow_up(
        session_id: str, run_id: str, request: run.SendFollowUpRequest
    ) -> Response:
        await container.send_follow_up.execute(session_id, run_id, request)
        return Response(status_code=202)

    @router.post("/{session_id}/runs/{run_id}/cancel", status_code=204)
    async def cancel_queued_run(session_id: str, run_id: str) -> Response:
        await container.cancel_queued_run.execute(session_id, run_id)
        return Response(status_code=204)

    @router.post(
        "/{session_id}/runs/{run_id}/stop", status_code=202, response_class=Response
    )
    async def stop_run(session_id: str, run_id: str) -> Response:
        await container.stop_run.execute(session_id, run_id)
        return Response(status_code=202)

    return router
