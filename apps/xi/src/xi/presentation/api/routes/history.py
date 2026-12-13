import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter

from ....application import history, session, tool_execution
from ....application.exceptions import NotFoundError
from ....application.run import GenerationPreview
from ....composition import AppContainer
from ....domain.session import SessionId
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

    @router.get("/{session_id}/run-event-page")
    async def get_run_event_page(
        session_id: str,
        run_id: str | None = None,
        cursor: EventCursor = 0,
        summarize_patches: bool = False,
        page_size: Annotated[
            int,
            Query(
                ge=1,
                le=100,
                description="Return run previews and a bounded first page. Continue through history_through when present.",
            ),
        ] = 64,
    ) -> session.GetRunEventPageResponse:
        return await container.get_run_event_page.execute(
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
        model_request_id: Annotated[int | None, Query(ge=1, le=MAX_EVENT_ID)] = None,
    ) -> history.ListSessionEventsResponse:
        return await container.list_session_events.execute(
            session_id,
            cursor,
            compact=True,
            defer_patch_inputs=True,
            model_request_id=model_request_id,
        )

    @router.get("/{session_id}/events/{event_id}")
    async def get_event(
        session_id: str, event_id: PathEventId
    ) -> history.SessionTimelineEntryDTO:
        return await container.get_session_event.execute(session_id, event_id)

    @router.get("/{session_id}/tool-executions/{execution_id}")
    async def get_tool_execution(
        session_id: str, execution_id: str
    ) -> tool_execution.ToolExecutionResponse:
        return await container.get_tool_execution.execute(session_id, execution_id)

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
            last_preview = None
            last_opening_run = None
            with container.event_feed.subscribe(
                SessionId(session_id), include_preview and through is None
            ) as updates:
                page: history.ListSessionEventsResponse | None = result
                while not await request.is_disconnected():
                    updates.ready.clear()
                    if page is not None:
                        for event in page.events:
                            cursor = event.id
                            yield f"id: {cursor}\nevent: activity\ndata: {event.model_dump_json()}\n\n"
                        if through is not None and (
                            not page.events or cursor >= through
                        ):
                            yield f"event: replay_end\ndata: {through}\n\n"
                            return
                        if page.events:
                            try:
                                page = await read_page(cursor)
                            except NotFoundError:
                                return
                            continue
                        page = None

                    # Drain committed history before publishing the latest transient state.
                    # A generation clear is produced only after its durable event is recorded.
                    if updates.history_changed:
                        updates.history_changed = False
                        try:
                            page = await read_page(cursor)
                        except NotFoundError:
                            return
                        continue

                    opening_run = (
                        updates.opening_run.value if updates.opening_run else None
                    )
                    if run_id is not None and opening_run != run_id:
                        opening_run = None
                    if opening_run != last_opening_run:
                        last_opening_run = opening_run
                        yield f"event: workspace_opening\ndata: {json.dumps(opening_run)}\n\n"

                    if updates.history_changed:
                        continue
                    preview = updates.preview
                    if preview is not None and (
                        (run_id is not None and preview.run_id != run_id)
                        or (
                            preview.kind == "reasoning"
                            and not include_reasoning_preview
                        )
                    ):
                        preview = None
                    if preview != last_preview:
                        last_preview = preview
                        payload = _preview_json.dump_json(preview).decode()
                        yield f"event: generation_preview\ndata: {payload}\n\n"
                    pending_summaries = tuple(updates.summary_updates)
                    updates.summary_updates.clear()
                    if through is None:
                        for summary_run in pending_summaries:
                            target = summary_run.value if summary_run else None
                            if run_id is not None and target != run_id:
                                continue
                            yield f"event: summary_updated\ndata: {json.dumps(target)}\n\n"

                    try:
                        async with asyncio.timeout(10):
                            await updates.ready.wait()
                    except TimeoutError:
                        yield ": keepalive\n\n"
                        updates.history_changed = True

        return StreamingResponse(
            stream(await read_page(cursor)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
