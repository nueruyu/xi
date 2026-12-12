from ...domain.run import Run, RunRepository
from ...domain.session import SessionSummaryRepository
from ...domain.session_job import RunExecution, SessionSummarization
from ._session_job_queue import SessionJobQueue


async def enqueue_run_execution(
    run: Run,
    runs: RunRepository,
    summaries: SessionSummaryRepository,
    queue: SessionJobQueue,
) -> None:
    """Prepare the preceding completed Run before scheduling execution."""
    previous = await runs.previous_finished_run_id(run)
    if previous is not None:
        checkpoint = await summaries.checkpoint(run.session_id)
        if checkpoint is None or checkpoint.run_id != previous:
            await queue.enqueue_next(
                run.session_id,
                SessionSummarization(previous, requires_queued_run=True),
            )
    await queue.enqueue(run.session_id, RunExecution(run.id))
