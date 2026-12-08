from aiosqlite import Connection
from pydantic import TypeAdapter

from ....application.run import EXECUTION_PURPOSE, RUN_SUMMARY_PURPOSE, ModelUsage
from .._schema import INFERENCE_USAGE_TABLE
from ._columns import column_names

_LEGACY_INFERENCE_ID = "legacy"


async def migrate_inference_usage(connection: Connection) -> None:
    if await column_names(connection, "inference_usage"):
        return
    legacy_execution = bool(await column_names(connection, "run_usage"))
    legacy_summary = bool(await column_names(connection, "run_summary_usage"))
    unknown = (
        TypeAdapter(ModelUsage)
        .dump_json(
            ModelUsage(
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                None,
                cost_incomplete=True,
                usage_incomplete=True,
            )
        )
        .decode()
    )
    await connection.execute("BEGIN IMMEDIATE")
    try:
        await connection.execute(INFERENCE_USAGE_TABLE)
        if legacy_execution:
            await connection.execute(
                """INSERT INTO inference_usage (run_id, purpose, inference_id, summary)
                   SELECT run_id, ?, run_id, summary FROM run_usage""",
                (EXECUTION_PURPOSE,),
            )
            await connection.execute("DROP TABLE run_usage")
        if legacy_summary:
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
        await connection.commit()
    except BaseException:
        await connection.rollback()
        raise
