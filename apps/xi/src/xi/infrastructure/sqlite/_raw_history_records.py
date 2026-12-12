from dataclasses import dataclass

from sqlalchemy.engine import RowMapping as Row

from ...application.history import HistoryEntry
from ._raw_history_cursor import HistoryCursor

# Instructions are independent sources, including legacy runs without a queued
# event. Follow-ups are positioned at acceptance, not at later delivery.
# Keep the CTE and union in SQL so the ordering and cursor for each record
# source can be read together.
HISTORY_RECORDS = """
WITH selected_runs AS (
    SELECT r.rowid AS run_order, r.id, r.initial_instruction_id
    FROM runs r
    WHERE r.session_id = :session AND r.rowid BETWEEN :start_run AND :through_run
      AND (:run IS NULL OR r.id = :run)
), records AS (
    SELECT r.run_order, r.id AS run_id, -1 AS position,
        'i:' || i.id AS reference, 'instruction' AS kind, i.prompt AS text,
        NULL AS detail, NULL AS tool, NULL AS execution_id, NULL AS repository,
        NULL AS delivered, 0 AS saved_output, NULL AS output_id
    FROM selected_runs r JOIN instructions i ON i.id = r.initial_instruction_id
    UNION ALL
    SELECT r.run_order, r.id, coalesce((
        SELECT min(e.id) FROM run_events e
        WHERE e.run_id = r.id AND e.kind = 'follow_up_accepted'
          AND e.detail = i.id
    ), 0) AS position,
        'i:' || i.id, 'follow_up', i.prompt, NULL, NULL, NULL, NULL, f.delivered, 0, NULL
    FROM selected_runs r JOIN run_follow_ups f ON f.run_id = r.id
    JOIN instructions i ON i.id = f.instruction_id
    UNION ALL
    SELECT r.run_order, r.id, e.id, 'e:' || e.id, e.kind, e.text,
        CASE WHEN e.kind = 'tool_execution_summarized' THEN execution.summary
            WHEN :prefer_tool_summaries AND execution.summary IS NOT NULL
            AND e.kind IN ('tool_call','tool_result','tool_error','tool_cancelled','tool_interrupted')
            AND EXISTS (
                SELECT 1 FROM run_events summary
                WHERE summary.run_id = e.run_id AND summary.tool_call_id = e.tool_call_id
                    AND summary.kind = 'tool_execution_summarized'
                    AND summary.id <= :through_event
            ) THEN NULL ELSE e.detail END,
        CASE WHEN e.kind IN (
            'tool_call', 'tool_started', 'tool_result', 'tool_error',
            'tool_cancelled', 'tool_interrupted', 'tool_reply', 'tool_rejected',
            'tool_output_summary', 'tool_execution_summarized'
        ) THEN e.text END,
        coalesce(e.tool_execution_id, execution.id), e.repository, NULL,
        CASE WHEN e.text = 'shell' AND execution.id IS NOT NULL
            AND e.kind IN ('tool_result','tool_error','tool_cancelled','tool_interrupted')
        THEN 1 ELSE 0 END, e.output_id
    FROM selected_runs r JOIN run_events e ON e.run_id = r.id
    LEFT JOIN tool_executions execution ON execution.run_id = e.run_id
        AND execution.call_id = e.tool_call_id AND execution.name = e.text
        AND e.kind IN ('tool_call','tool_started','tool_result','tool_error',
                       'tool_cancelled','tool_interrupted','tool_output_summary',
                       'tool_execution_summarized')
    WHERE e.id <= :through_event AND e.kind NOT IN ('tool_progress','usage_updated')
)
SELECT * FROM records
WHERE position <= :through_event
  AND (run_order, position, reference) >= (:start_run, :position, :reference)
  AND (:tool IS NULL OR tool = :tool)
  AND (:kind IS NULL OR kind = :kind)
ORDER BY run_order, position, reference
LIMIT :record_limit
"""

_FIELDS = ("text", "detail", "stdout", "stderr")


@dataclass(frozen=True, slots=True)
class HistoryRecord:
    run_order: int
    run_id: str
    position: int
    reference: str
    kind: str
    text: str
    detail: str | None
    tool: str | None
    execution_id: str | None
    repository: str | None
    delivered: bool | None
    saved_output: bool
    output_id: str | None

    @classmethod
    def from_row(cls, row: Row) -> "HistoryRecord":
        return cls(
            row["run_order"],
            row["run_id"],
            row["position"],
            row["reference"],
            row["kind"],
            row["text"],
            row["detail"],
            row["tool"],
            row["execution_id"],
            row["repository"],
            bool(row["delivered"]) if row["delivered"] is not None else None,
            bool(row["saved_output"]),
            row["output_id"],
        )

    def start(self, cursor: HistoryCursor) -> tuple[int, int]:
        if (self.run_order, self.position, self.reference) == (
            cursor.run_order,
            cursor.position,
            cursor.reference,
        ):
            return cursor.field, cursor.offset
        return 0, 0

    def cursor(self, snapshot: HistoryCursor, field: int, offset: int) -> HistoryCursor:
        return snapshot.at(self.run_order, self.position, self.reference, field, offset)

    def entry(
        self,
        snapshot: HistoryCursor,
        field: int,
        offset: int,
        total: int,
        text: str,
        *,
        snippet_offset: int | None = None,
    ) -> HistoryEntry:
        return HistoryEntry(
            self.run_id,
            self.reference,
            self.kind,
            _FIELDS[field],
            offset,
            total,
            text,
            self.cursor(snapshot, field, offset).encode(),
            self.tool,
            self.execution_id,
            self.repository,
            self.delivered,
            snippet_offset,
            self.output_id,
        )

    def content(self, field: int) -> bytes | None:
        value = self.text if field == 0 else self.detail
        return value.encode("utf-8") if value is not None else None
