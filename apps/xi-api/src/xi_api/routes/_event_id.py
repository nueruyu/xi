from typing import Annotated

from fastapi import Path, Query

MAX_EVENT_ID = (1 << 63) - 1

EventCursor = Annotated[int, Query(ge=0, le=MAX_EVENT_ID)]
PathEventId = Annotated[int, Path(ge=1, le=MAX_EVENT_ID)]
QueryEventId = Annotated[int, Query(ge=1, le=MAX_EVENT_ID)]
