from alembic.operations import Operations
from sqlalchemy import Text, column, func, literal, select, table
from sqlalchemy.engine import Connection

from .._schema import create_inference_usage, create_run_metrics
from ._columns import column_names

_EXECUTION_PURPOSE = "execution"
_RUN_SUMMARY_PURPOSE = "run_summary"
_LEGACY_INFERENCE_ID = "legacy"
_UNKNOWN_USAGE = (
    '{"requests":0,"input_tokens":0,"output_tokens":0,"cache_read_tokens":0,'
    '"cache_write_tokens":0,"reasoning_tokens":0,"cost_usd":null,'
    '"unmeasured_requests":0,"cost_incomplete":true,"usage_incomplete":true}'
)

_usage = table(
    "inference_usage",
    column("run_id", Text),
    column("purpose", Text),
    column("inference_id", Text),
    column("summary", Text),
)
_USAGE_COLUMNS = ("run_id", "purpose", "inference_id", "summary")
_METRIC_FIELDS = ("tool_calls", "peak_context_window_used", "history_tokens_estimate")


def _migrate_usage_records(connection: Connection, ops: Operations) -> None:
    create_inference_usage(ops)
    if column_names(connection, "run_usage"):
        legacy = table("run_usage", column("run_id", Text), column("summary", Text))
        connection.execute(
            _usage.insert().from_select(
                _USAGE_COLUMNS,
                select(
                    legacy.c.run_id,
                    literal(_EXECUTION_PURPOSE),
                    legacy.c.run_id,
                    legacy.c.summary,
                ),
            )
        )
        ops.drop_table("run_usage")
    if column_names(connection, "run_summary_usage"):
        legacy = table(
            "run_summary_usage",
            column("run_id", Text),
            column("inference_id", Text),
            column("summary", Text),
        )
        connection.execute(
            _usage.insert().from_select(
                _USAGE_COLUMNS,
                select(
                    legacy.c.run_id,
                    literal(_RUN_SUMMARY_PURPOSE),
                    legacy.c.inference_id,
                    legacy.c.summary,
                ),
            )
        )
        ops.drop_table("run_summary_usage")
    runs = table("runs", column("id", Text), column("summary", Text))
    existing = select(1).where(
        _usage.c.run_id == runs.c.id, _usage.c.purpose == _RUN_SUMMARY_PURPOSE
    )
    connection.execute(
        _usage.insert().from_select(
            _USAGE_COLUMNS,
            select(
                runs.c.id,
                literal(_RUN_SUMMARY_PURPOSE),
                literal(_LEGACY_INFERENCE_ID),
                literal(_UNKNOWN_USAGE),
            ).where(runs.c.summary.is_not(None), ~existing.exists()),
        )
    )


def _separate_agent_metrics(connection: Connection, ops: Operations) -> None:
    create_run_metrics(ops)
    # Legacy execution usage had one cumulative row per run, including metrics.
    metrics = table("run_metrics", column("run_id", Text), column("metrics", Text))
    fields = [
        item
        for name in _METRIC_FIELDS
        for item in (name, func.json_extract(_usage.c.summary, f"$.{name}"))
    ]
    connection.execute(
        metrics.insert().from_select(
            ("run_id", "metrics"),
            select(_usage.c.run_id, func.json_object(*fields)).where(
                _usage.c.purpose == _EXECUTION_PURPOSE,
                func.json_type(_usage.c.summary, "$.tool_calls") == "integer",
            ),
        )
    )
    connection.execute(
        _usage.update().values(
            summary=func.json_remove(
                _usage.c.summary, *(f"$.{name}" for name in _METRIC_FIELDS)
            )
        )
    )


def migrate_inference_usage(connection: Connection, ops: Operations) -> None:
    usage_exists = bool(column_names(connection, "inference_usage"))
    metrics_exist = bool(column_names(connection, "run_metrics"))
    if usage_exists and metrics_exist:
        return
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        if not usage_exists:
            _migrate_usage_records(connection, ops)
        if not metrics_exist:
            _separate_agent_metrics(connection, ops)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
