from typing import Annotated

from fastapi import Path, Query

MAX_EVENT_ID = (1 << 63) - 1
_MIN_EVENT_ID = -(1 << 63)

EventCursor = Annotated[int, Query(ge=0, le=MAX_EVENT_ID)]
# Existing activity reads accept signed cursors, and missing event IDs return 404.
HistoryCursor = Annotated[int, Query(ge=_MIN_EVENT_ID, le=MAX_EVENT_ID)]
PathEventId = Annotated[int, Path(ge=_MIN_EVENT_ID, le=MAX_EVENT_ID)]
QueryEventId = Annotated[int, Query(ge=1, le=MAX_EVENT_ID)]
