from ....domain.run import Instruction, RunId, RunRepository


class ListPendingInstructions:
    def __init__(self, runs: RunRepository) -> None:
        self._runs = runs

    async def execute(self, run_id: RunId) -> list[Instruction]:
        run = await self._runs.get(run_id)
        if run is None:
            raise RuntimeError("An executing run must still exist.")
        return run.pending_instructions() if run.status == "running" else []
