from collections.abc import Callable
from typing import Literal

from ....domain.session import SessionId
from .._dto import ListSessionsResponse, SessionListItemDTO
from .._mapping import session_dto
from .._query_service import SessionQueryService


class ListSessions:
    def __init__(
        self,
        queries: SessionQueryService,
        has_pending_approval: Callable[[SessionId], bool],
    ) -> None:
        self._queries = queries
        self._has_pending_approval = has_pending_approval

    async def execute(self) -> ListSessionsResponse:
        items: list[SessionListItemDTO] = []
        for item in await self._queries.list_sessions():
            state: Literal["approval", "running", "stopping", "queued"] | None
            if item.active_state == "running" and self._has_pending_approval(
                item.session.id
            ):
                state = "approval"
            elif item.active_state is not None:
                state = item.active_state
            else:
                state = "queued" if item.queued_runs else None
            items.append(
                SessionListItemDTO(
                    **session_dto(item.session).model_dump(),
                    work_state=state,
                    queued_runs=item.queued_runs,
                    last_event_id=item.last_event_id,
                )
            )
        return ListSessionsResponse(sessions=items)
