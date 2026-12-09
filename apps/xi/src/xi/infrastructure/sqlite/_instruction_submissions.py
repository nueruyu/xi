from uuid import UUID

from ...application.run import InstructionSubmissions, SubmittedInstruction
from ...domain.run import InstructionId, RunId
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._rows import fetch_rows


class SqliteInstructionSubmissions(InstructionSubmissions):
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    async def find(
        self, session_id: SessionId, submission_id: UUID
    ) -> SubmittedInstruction | None:
        async with self._database.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT run_id, instruction_id FROM instruction_submissions
                   WHERE session_id = ? AND submission_id = ?""",
                (session_id.value, submission_id.hex),
            )
        row = next(iter(rows), None)
        if row is None:
            return None
        return SubmittedInstruction(
            RunId(row["run_id"]), InstructionId(row["instruction_id"])
        )

    async def record(
        self,
        session_id: SessionId,
        submission_id: UUID,
        submitted: SubmittedInstruction,
    ) -> None:
        async with self._database.write_connection() as connection:
            await connection.exec_driver_sql(
                """INSERT INTO instruction_submissions
                       (session_id, submission_id, run_id, instruction_id)
                   VALUES (?, ?, ?, ?)""",
                (
                    session_id.value,
                    submission_id.hex,
                    submitted.run_id.value,
                    submitted.instruction_id.value,
                ),
            )
