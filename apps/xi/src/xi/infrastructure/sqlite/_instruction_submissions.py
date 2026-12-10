from uuid import UUID

from sqlalchemy import select
from xi_db import instruction_submissions

from ...application.run import InstructionSubmissions, SubmittedInstruction
from ...domain.run import InstructionId, RunId
from ...domain.session import SessionId
from ._database import SqliteDatabase


class SqliteInstructionSubmissions(InstructionSubmissions):
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    async def find(
        self, session_id: SessionId, submission_id: UUID
    ) -> SubmittedInstruction | None:
        async with self._database.connection() as connection:
            result = await connection.execute(
                select(
                    instruction_submissions.c.run_id,
                    instruction_submissions.c.instruction_id,
                ).where(
                    instruction_submissions.c.session_id == session_id.value,
                    instruction_submissions.c.submission_id == submission_id.hex,
                )
            )
        row = result.mappings().first()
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
            await connection.execute(
                instruction_submissions.insert().values(
                    session_id=session_id.value,
                    submission_id=submission_id.hex,
                    run_id=submitted.run_id.value,
                    instruction_id=submitted.instruction_id.value,
                )
            )
