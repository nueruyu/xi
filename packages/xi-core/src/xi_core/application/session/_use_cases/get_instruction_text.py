from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import InstructionTextRequest
from .._query_service import SessionQueryService


class GetInstructionText:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self, session_id: str, request: InstructionTextRequest
    ) -> dict[str, str | None]:
        if not request.characters_only and len(request.ids) > 32:
            raise ValueError("Request at most 32 full instructions at a time.")
        result = await self._queries.instruction_text(
            SessionId(session_id),
            request.ids,
            request.characters_only,
            bucketed=request.bucketed,
        )
        if len(result) != len(set(request.ids)):
            raise NotFoundError("Instruction not found in this session.")
        return result
