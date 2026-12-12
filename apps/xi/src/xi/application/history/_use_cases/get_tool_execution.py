from ....domain.session import SessionId
from ....domain.tool_execution import ToolExecutionId
from ...exceptions import NotFoundError
from .._dto import ListSessionEventsResponse
from .._mapping import timeline_entry_dto
from .._query_service import HistoryQueryService


class GetToolExecution:
    def __init__(self, queries: HistoryQueryService) -> None:
        self._queries = queries

    async def execute(
        self, session_id: str, execution_id: str
    ) -> ListSessionEventsResponse:
        events = await self._queries.tool_execution(
            SessionId(session_id), ToolExecutionId(execution_id)
        )
        if events is None:
            raise NotFoundError("Tool execution not found.")
        return ListSessionEventsResponse(
            events=[timeline_entry_dto(event) for event in events]
        )
