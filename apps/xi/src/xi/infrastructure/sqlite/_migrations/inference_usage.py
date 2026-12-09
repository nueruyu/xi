from aiosqlite import Connection
from pydantic import TypeAdapter

from ....application.run import EXECUTION_PURPOSE, RUN_SUMMARY_PURPOSE, ModelUsage
from .._schema import INFERENCE_USAGE_TABLE, RUN_METRICS_TABLE
from ._columns import column_names

_LEGACY_INFERENCE_ID = "legacy"


async def _migrate_usage_records(connection: Connection) -> None:
    unknown = (
        TypeAdapter(ModelUsage)
        .dump_json(
            ModelUsage(
                requests=0,
                input_tokens=0,
                output_tokens=0,
                cache_read_tokens=0,
                cache_write_tokens=0,
                reasoning_tokens=0,
                cost_usd=None,
                cost_incomplete=True,
                usage_incomplete=True,
            )
        )
        .decode()
    )
    await connection.execute(INFERENCE_USAGE_TABLE)
    if await column_names(connection, "run_usage"):
        await connection.execute(
            """INSERT INTO inference_usage (run_id, purpose, inference_id, summary)
               SELECT run_id, ?, run_id, summary FROM run_usage""",
            (EXECUTION_PURPOSE,),
        )
        await connection.execute("DROP TABLE run_usage")
    if await column_names(connection, "run_summary_usage"):
        await connection.execute(
            """INSERT INTO inference_usage (run_id, purpose, inference_id, summary)
               SELECT run_id, ?, inference_id, summary FROM run_summary_usage""",
            (RUN_SUMMARY_PURPOSE,),
        )
        await connection.execute("DROP TABLE run_summary_usage")
    await connection.execute(
        """INSERT INTO inference_usage (run_id, purpose, inference_id, summary)
           SELECT r.id, ?, ?, ? FROM runs r
           WHERE r.summary IS NOT NULL AND NOT EXISTS (
               SELECT 1 FROM inference_usage u WHERE u.run_id = r.id AND u.purpose = ?
           )""",
        (RUN_SUMMARY_PURPOSE, _LEGACY_INFERENCE_ID, unknown, RUN_SUMMARY_PURPOSE),
    )


async def _separate_agent_metrics(connection: Connection) -> None:
    await connection.execute(RUN_METRICS_TABLE)
    # Legacy execution usage had one cumulative row per run, including metrics.
    await connection.execute(
        """INSERT INTO run_metrics (run_id, metrics)
           SELECT run_id, json_object(
               'tool_calls', json_extract(summary, '$.tool_calls'),
               'peak_context_window_used', json_extract(summary, '$.peak_context_window_used'),
               'history_tokens_estimate', json_extract(summary, '$.history_tokens_estimate')
           ) FROM inference_usage
           WHERE purpose = ? AND json_type(summary, '$.tool_calls') = 'integer'""",
        (EXECUTION_PURPOSE,),
    )
    await connection.execute(
        """UPDATE inference_usage SET summary = json_remove(
               summary, '$.tool_calls', '$.peak_context_window_used', '$.history_tokens_estimate'
           )"""
    )


async def migrate_inference_usage(connection: Connection) -> None:
    usage_exists = bool(await column_names(connection, "inference_usage"))
    metrics_exist = bool(await column_names(connection, "run_metrics"))
    if usage_exists and metrics_exist:
        return
    await connection.execute("BEGIN IMMEDIATE")
    try:
        if not usage_exists:
            await _migrate_usage_records(connection)
        if not metrics_exist:
            await _separate_agent_metrics(connection)
        await connection.commit()
    except BaseException:
        await connection.rollback()
        raise
