from ._dto import SessionTimelineEntryDTO
from ._tool_events import TOOL_EVENT_STATES
from ._view import SessionTimelineEntry


def timeline_entry_dto(entry: SessionTimelineEntry) -> SessionTimelineEntryDTO:
    return SessionTimelineEntryDTO(
        id=entry.cursor,
        run_id=entry.run_id.value,
        kind=entry.kind,
        tool_state=TOOL_EVENT_STATES.get(entry.kind),
        text=entry.text,
        diff_lines=entry.diff_lines,
        detail=entry.detail,
        repository=entry.repository,
        tool_call_id=entry.tool_call_id,
        observed_at=entry.observed_at,
        detail_deferred=entry.detail_deferred,
        text_deferred=entry.text_deferred,
        activity_id=entry.activity_id,
        output_id=entry.output_id,
        final_output_ids=list(entry.final_output_ids)
        if entry.final_output_ids is not None
        else None,
    )
