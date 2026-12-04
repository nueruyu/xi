import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter
from xi_core.application import history, session
from xi_core.application.exceptions import NotFoundError
from xi_core.application.run import GenerationPreview
from xi_core.domain.session import SessionId

from .._composition import AppContainer
from ._event_id import (
    MAX_EVENT_ID,
    EventCursor,
    HistoryCursor,
    PathEventId,
    QueryEventId,
)

_preview_json = TypeAdapter(GenerationPreview | None)


def history_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["history"])

    @router.post("/{session_id}/instruction-text")
    async def get_instruction_text(
        session_id: str, request: history.InstructionTextRequest
    ) -> dict[str, str | None]:
        """Read original instructions or the same character summaries used for archived answers."""
        return await container.get_instruction_text.execute(session_id, request)

    @router.get("/{session_id}/message-characters")
    async def get_message_characters(
        session_id: str,
        ids: Annotated[
            list[QueryEventId],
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
            list[QueryEventId],
            Query(min_length=1, max_length=32),
        ],
    ) -> dict[int, str]:
        return await container.get_message_bodies.execute(session_id, ids)

    @router.get("/{session_id}/patches/{event_id}")
    async def get_patch(session_id: str, event_id: PathEventId) -> str:
        return await container.get_session_patch.execute(session_id, event_id)

    @router.get("/{session_id}/run-history")
    async def get_run_history(
        session_id: str,
        run_id: str | None = None,
        cursor: EventCursor = 0,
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

    @router.get("/{session_id}/runs/{run_id}/tools")
    async def get_tool_activity(
        session_id: str,
        run_id: str,
        through: QueryEventId,
        cursor: EventCursor = 0,
    ) -> history.ListSessionEventsResponse:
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
        session_id: str,
        cursor: HistoryCursor = 0,
        defer_patch_inputs: bool = False,
        run_ids: Annotated[list[str] | None, Query(min_length=1, max_length=50)] = None,
    ) -> history.RunHistoryPageResponse | history.ListSessionEventsResponse:
        if run_ids is not None:
            return await container.read_run_history_page.execute(
                session_id, run_ids, cursor, defer_patch_inputs=defer_patch_inputs
            )
        return await container.list_session_events.execute(
            session_id,
            cursor,
            compact=True,
            defer_patch_inputs=defer_patch_inputs,
        )

    @router.get("/{session_id}/events/{event_id}")
    async def get_event(
        session_id: str, event_id: PathEventId
    ) -> history.SessionTimelineEntryDTO:
        return await container.get_session_event.execute(session_id, event_id)

    @router.get(
        "/{session_id}/events",
        response_class=StreamingResponse,
        responses={
            200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}
        },
    )
    async def stream_events(
        session_id: str,
        request: Request,
        cursor: HistoryCursor = 0,
        defer_patches: bool = False,
        include_preview: bool = False,
        include_reasoning_preview: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        run_id: str | None = None,
        summarize_patches: bool = False,
        through: Annotated[int | None, Query(ge=1, le=MAX_EVENT_ID)] = None,
    ) -> StreamingResponse:
        try:
            cursor = max(0, cursor, int(request.headers.get("last-event-id", "0")))
        except ValueError as exc:
            raise HTTPException(400, "Invalid event cursor.") from exc
        if cursor > MAX_EVENT_ID:
            raise HTTPException(400, "Invalid event cursor.")

        async def read_page(after: int) -> history.ListSessionEventsResponse:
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
            result: history.ListSessionEventsResponse,
        ) -> AsyncIterator[str]:
            nonlocal cursor
            idle = 0
            last_preview = None
            while not await request.is_disconnected():
                for event in result.events:
                    cursor = event.id
                    yield f"id: {cursor}\nevent: activity\ndata: {event.model_dump_json()}\n\n"
                if through is not None and (not result.events or cursor >= through):
                    # The last preview in a snapshot can be replaced while reading it.
                    yield f"event: replay_end\ndata: {through}\n\n"
                    return
                if include_preview and through is None:
                    preview = container.coding_agent.generation_preview(
                        SessionId(session_id)
                    )
                    if preview and run_id is not None and preview.run_id != run_id:
                        preview = None
                    if (
                        preview is not None
                        and preview.kind == "reasoning"
                        and not include_reasoning_preview
                    ):
                        preview = None
                    if preview != last_preview:
                        last_preview = preview
                        payload = _preview_json.dump_json(preview).decode()
                        yield f"event: generation_preview\ndata: {payload}\n\n"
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
