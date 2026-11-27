import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from xi_core.application import sessions
from xi_core.application.exceptions import NotFoundError

from .._composition import AppContainer


def session_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["sessions"])

    @router.get("")
    async def list_sessions() -> sessions.ListSessionsResponse:
        return await container.list_sessions.execute()

    @router.post("", status_code=201)
    async def create_session(
        request: sessions.CreateSessionRequest,
    ) -> sessions.CreateSessionResponse:
        return await container.create_session.execute(request)

    @router.get("/{session_id}")
    async def get_session(session_id: str) -> sessions.GetSessionResponse:
        return await container.get_session.execute(session_id)

    @router.delete("/{session_id}", status_code=204)
    async def delete_session(session_id: str) -> Response:
        await container.delete_session.execute(session_id)
        return Response(status_code=204)

    @router.post("/{session_id}/messages", status_code=202)
    async def send_message(
        session_id: str,
        request: sessions.SendMessageRequest,
    ) -> sessions.SendMessageResponse:
        return await container.send_message.execute(session_id, request)

    @router.post("/{session_id}/runs/{run_id}/follow-ups", status_code=202)
    async def send_follow_up(
        session_id: str, run_id: str, request: sessions.SendFollowUpRequest
    ) -> Response:
        await container.send_follow_up.execute(session_id, run_id, request)
        return Response(status_code=202)

    @router.post("/{session_id}/runs/{run_id}/stop", status_code=202)
    async def stop_run(session_id: str, run_id: str) -> Response:
        await container.stop_run.execute(session_id, run_id)
        return Response(status_code=202)

    @router.get("/{session_id}/events")
    async def stream_events(
        session_id: str, request: Request, cursor: int = 0
    ) -> StreamingResponse:
        try:
            cursor = max(0, cursor, int(request.headers.get("last-event-id", "0")))
        except ValueError as exc:
            raise HTTPException(400, "Invalid event cursor.") from exc
        await container.list_session_events.execute(session_id, cursor)

        async def stream() -> AsyncIterator[str]:
            nonlocal cursor
            idle = 0
            while not await request.is_disconnected():
                try:
                    result = await container.list_session_events.execute(
                        session_id, cursor
                    )
                except NotFoundError:
                    return
                if result.events:
                    for event in result.events:
                        cursor = event.id
                        yield f"id: {cursor}\nevent: activity\ndata: {event.model_dump_json()}\n\n"
                    idle = 0
                else:
                    idle += 1
                    if idle >= 20:
                        yield ": keepalive\n\n"
                        idle = 0
                    await asyncio.sleep(0.5)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
