import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from xi_core.application import session
from xi_core.application.exceptions import NotFoundError

from .._composition import AppContainer


def session_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["sessions"])

    @router.get("")
    async def list_sessions() -> session.ListSessionsResponse:
        return await container.list_sessions.execute()

    @router.post("", status_code=201)
    async def create_session(
        request: session.CreateSessionRequest,
    ) -> session.CreateSessionResponse:
        return await container.create_session.execute(request)

    @router.get("/{session_id}")
    async def get_session(
        session_id: str,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        include_events: bool = True,
        run_previews: Annotated[
            bool,
            Query(
                description="Return a run index with single-line prompt previews, without follow-ups or activity."
            ),
        ] = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        message_window: Annotated[int | None, Query(ge=1, le=1000)] = None,
    ) -> session.GetSessionResponse:
        return await container.get_session.execute(
            session_id,
            defer_patches=defer_patches,
            compact=compact,
            defer_patch_inputs=defer_patch_inputs,
            include_events=include_events,
            run_previews=run_previews,
            defer_old_tools=defer_old_tools,
            defer_old_instructions=defer_old_instructions,
            message_window=message_window,
        )

    @router.post("/{session_id}/instruction-text")
    async def get_instruction_text(
        session_id: str, request: session.InstructionTextRequest
    ) -> dict[str, str | None]:
        """Read original instructions or the same character summaries used for archived answers."""
        return await container.get_instruction_text.execute(session_id, request)

    @router.get("/{session_id}/message-characters")
    async def get_message_characters(
        session_id: str,
        ids: Annotated[
            list[Annotated[int, Query(ge=1, le=2**63 - 1)]],
            Query(min_length=1, max_length=256),
        ],
        bucketed: bool = False,
    ) -> dict[int, str | None]:
        """Return literal character sets, or null when the full message needs checking.

        With bucketed=true, a leading tilde marks a hexadecimal mask. A character's
        bucket is its Unicode code point modulo 960. A clear bit rules it out.
        """
        return await container.get_message_characters.execute(
            session_id, ids, bucketed=bucketed
        )

    @router.get("/{session_id}/message-bodies")
    async def get_message_bodies(
        session_id: str,
        ids: Annotated[
            list[Annotated[int, Query(ge=1, le=2**63 - 1)]],
            Query(min_length=1, max_length=32),
        ],
    ) -> dict[int, str]:
        return await container.get_message_bodies.execute(session_id, ids)

    @router.get("/{session_id}/patches/{event_id}")
    async def get_patch(session_id: str, event_id: int) -> str:
        return await container.get_session_patch.execute(session_id, event_id)

    @router.get("/{session_id}/repository-policy")
    async def get_repository_policy(session_id: str) -> session.SessionPolicyDTO:
        return await container.get_repository_policy.execute(session_id)

    @router.put("/{session_id}/repository-policy")
    async def save_repository_policy(
        session_id: str, request: session.SaveSessionPolicyRequest
    ) -> session.SessionPolicyDTO:
        return await container.save_repository_policy.execute(session_id, request)

    @router.patch("/{session_id}")
    async def rename_session(
        session_id: str, request: session.RenameSessionRequest
    ) -> session.SessionDTO:
        return await container.rename_session.execute(session_id, request)

    @router.delete("/{session_id}", status_code=204)
    async def delete_session(session_id: str) -> Response:
        await container.delete_session.execute(session_id)
        return Response(status_code=204)

    @router.get("/{session_id}/run-history")
    async def get_run_history(
        session_id: str,
        run_id: str | None = None,
        cursor: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
        summarize_patches: bool = False,
        page_size: Annotated[
            int | None,
            Query(
                ge=1,
                le=100,
                description="Return run previews and a bounded first page. Continue through history_through when present.",
            ),
        ] = None,
    ) -> session.GetSessionResponse:
        return await container.get_run_history.execute(
            session_id,
            run_id,
            cursor,
            summarize_patches=summarize_patches,
            page_size=page_size,
        )

    @router.get("/{session_id}/runs")
    async def list_session_runs(
        session_id: str, after: Annotated[int | None, Query(ge=0, le=2**63 - 1)] = None
    ) -> session.ListSessionRunsResponse:
        return await container.list_session_runs.execute(session_id, after)

    @router.get("/{session_id}/runs/{run_id}/tools")
    async def get_tool_activity(
        session_id: str,
        run_id: str,
        through: Annotated[int, Query(ge=1, le=2**63 - 1)],
        cursor: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
    ) -> session.ListSessionEventsResponse:
        return await container.list_session_events.execute(
            session_id,
            cursor,
            compact=True,
            defer_patch_inputs=True,
            run_id=run_id,
            through=through,
            tools_only=True,
        )

    @router.get("/{session_id}/activity")
    async def list_activity(
        session_id: str, cursor: int = 0, defer_patch_inputs: bool = False
    ) -> session.ListSessionEventsResponse:
        return await container.list_session_events.execute(
            session_id, cursor, compact=True, defer_patch_inputs=defer_patch_inputs
        )

    @router.get("/{session_id}/events/{event_id}")
    async def get_event(
        session_id: str, event_id: int
    ) -> session.SessionTimelineEntryDTO:
        return await container.get_session_event.execute(session_id, event_id)

    @router.get("/{session_id}/events")
    async def stream_events(
        session_id: str,
        request: Request,
        cursor: int = 0,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        run_id: str | None = None,
        summarize_patches: bool = False,
        through: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    ) -> StreamingResponse:
        try:
            cursor = max(0, cursor, int(request.headers.get("last-event-id", "0")))
        except ValueError as exc:
            raise HTTPException(400, "Invalid event cursor.") from exc

        async def read_page(after: int) -> session.ListSessionEventsResponse:
            return await container.list_session_events.execute(
                session_id,
                after,
                defer_patches=defer_patches,
                compact=compact,
                defer_patch_inputs=defer_patch_inputs,
                run_id=run_id,
                summarize_patches=summarize_patches,
                through=through,
            )

        async def stream(
            result: session.ListSessionEventsResponse,
        ) -> AsyncIterator[str]:
            nonlocal cursor
            idle = 0
            while not await request.is_disconnected():
                for event in result.events:
                    cursor = event.id
                    yield f"id: {cursor}\nevent: activity\ndata: {event.model_dump_json()}\n\n"
                if through is not None and (not result.events or cursor >= through):
                    # The last preview in a snapshot can be replaced while reading it.
                    yield f"event: replay_end\ndata: {through}\n\n"
                    return
                if result.events:
                    idle = 0
                else:
                    idle += 1
                    if idle >= 20:
                        yield ": keepalive\n\n"
                        idle = 0
                    await asyncio.sleep(0.5)
                try:
                    result = await read_page(cursor)
                except NotFoundError:
                    return

        return StreamingResponse(
            stream(await read_page(cursor)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
