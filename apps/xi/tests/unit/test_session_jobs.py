import asyncio
from datetime import UTC, datetime

import pytest
from xi.application.session_job import SessionJobService
from xi.domain.exceptions import ConflictError
from xi.domain.run import RunId
from xi.domain.session import SessionId
from xi.domain.session_job import RunExecution, SessionJob, SessionSummarization
from xi.infrastructure.runtime import (
    InMemorySessionJobRepository,
    JobResult,
    SessionJobWorker,
)


def _operation(value: str) -> RunExecution:
    return RunExecution(RunId(value))


def _jobs() -> SessionJobService:
    return SessionJobService(InMemorySessionJobRepository())


def test_claims_only_one_job_per_session_in_queue_order() -> None:
    jobs = _jobs()
    first = jobs.enqueue(SessionId("a"), _operation("1"))
    assert jobs.enqueue(SessionId("a"), _operation("1")) == first
    second = jobs.enqueue(SessionId("a"), _operation("2"))
    other = jobs.enqueue(SessionId("b"), _operation("3"))
    assert [job.id for job in jobs.claim_ready()] == [first, other]
    assert jobs.claim_ready() == ()
    jobs.cancel(first)
    assert jobs.get(first).status == "cancelling"
    assert jobs.claim_ready() == ()
    jobs.finish(first, "cancelled")
    assert [job.id for job in jobs.claim_ready()] == [second]
    assert [job.id for job in jobs.list(SessionId("a"))] == [first, second]


async def test_wait_and_cancel_queued_job() -> None:
    jobs = _jobs()
    job_id = jobs.enqueue(SessionId("a"), _operation("1"))
    waiter = asyncio.create_task(jobs.wait(job_id, timeout=1))
    await asyncio.sleep(0)
    jobs.cancel(job_id)
    terminal = await waiter
    assert terminal.status == "cancelled"
    assert terminal.started_at is None
    assert terminal.finished_at is not None
    assert jobs.claim_ready() == ()
    with pytest.raises(ConflictError):
        terminal.start(datetime.now(UTC))


async def test_wait_timeout_does_not_cancel_job() -> None:
    jobs = _jobs()
    job_id = jobs.enqueue(SessionId("a"), _operation("1"))
    with pytest.raises(TimeoutError):
        await jobs.wait(job_id, timeout=0)
    assert jobs.get(job_id).status == "queued"


async def test_worker_runs_sessions_in_parallel_and_waits_for_cleanup() -> None:
    jobs = _jobs()
    first = jobs.enqueue(SessionId("a"), _operation("1"))
    second = jobs.enqueue(SessionId("a"), _operation("2"))
    other = jobs.enqueue(SessionId("b"), _operation("3"))
    started = asyncio.Event()
    cleaning = asyncio.Event()
    release = asyncio.Event()

    async def handle(job: SessionJob) -> JobResult:
        if job.id == first:
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await release.wait()
        return JobResult("completed")

    worker = SessionJobWorker(jobs, {RunExecution: handle}, poll_interval=0.001)
    task = asyncio.create_task(worker.run())
    try:
        await asyncio.wait_for(started.wait(), 1)
        assert (await jobs.wait(other, timeout=1)).status == "completed"
        jobs.cancel(first)
        await asyncio.wait_for(cleaning.wait(), 1)
        assert jobs.get(second).status == "queued"
        release.set()
        assert (await jobs.wait(first, timeout=1)).status == "cancelled"
        assert (await jobs.wait(second, timeout=1)).status == "completed"
    finally:
        release.set()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


async def test_failed_job_does_not_block_following_job() -> None:
    jobs = _jobs()
    first = jobs.enqueue(SessionId("a"), _operation("1"))
    second = jobs.enqueue(SessionId("a"), _operation("2"))

    async def handle(job: SessionJob) -> JobResult:
        if job.id == first:
            raise RuntimeError("execution failed")
        return JobResult("completed")

    worker = SessionJobWorker(jobs, {RunExecution: handle}, poll_interval=0.001)
    task = asyncio.create_task(worker.run())
    try:
        failed = await jobs.wait(first, timeout=1)
        assert failed.status == "failed"
        assert failed.error == "execution failed"
        assert (await jobs.wait(second, timeout=1)).status == "completed"
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


def test_enqueue_next_precedes_queued_jobs_but_not_running_job() -> None:
    jobs = _jobs()
    session = SessionId("a")
    first = jobs.enqueue(session, _operation("first"))
    second = jobs.enqueue(session, _operation("second"))
    assert [job.id for job in jobs.claim_ready()] == [first]
    summary = jobs.enqueue_next(session, SessionSummarization(RunId("first")))
    assert jobs.claim_ready() == ()
    jobs.finish(first, "completed")
    assert [job.id for job in jobs.claim_ready()] == [summary]
    jobs.finish(summary, "completed")
    assert [job.id for job in jobs.claim_ready()] == [second]


@pytest.mark.parametrize("started", [False, True])
def test_preparation_is_cancelled_when_last_queued_run_is_cancelled(
    started: bool,
) -> None:
    jobs = _jobs()
    session = SessionId("a")
    operation = SessionSummarization(RunId("previous"), requires_queued_run=True)
    summary = jobs.enqueue_next(session, operation)
    first = jobs.enqueue(session, _operation("first"))
    second = jobs.enqueue(session, _operation("second"))
    if started:
        assert [job.id for job in jobs.claim_ready()] == [summary]

    jobs.cancel(first)
    assert jobs.get(summary).status == ("running" if started else "queued")
    jobs.cancel(second)
    assert jobs.get(summary).status == ("cancelling" if started else "cancelled")

    # New work must not reuse a preparation job that is being cancelled.
    replacement = jobs.enqueue_next(session, operation)
    assert replacement != summary
    third = jobs.enqueue(session, _operation("third"))
    if started:
        assert jobs.claim_ready() == ()
        jobs.finish(summary, "cancelled")
    assert [job.id for job in jobs.claim_ready()] == [replacement]
    jobs.finish(replacement, "completed")
    assert [job.id for job in jobs.claim_ready()] == [third]


@pytest.mark.parametrize("preparation_first", [False, True])
def test_completion_summary_supersedes_preparation_and_survives_cancellation(
    preparation_first: bool,
) -> None:
    jobs = _jobs()
    session = SessionId("a")
    completion = SessionSummarization(RunId("previous"))
    preparation = SessionSummarization(RunId("previous"), requires_queued_run=True)
    first, second = (
        (preparation, completion) if preparation_first else (completion, preparation)
    )
    summary = jobs.enqueue_next(session, first)
    run = jobs.enqueue(session, _operation("next"))
    assert jobs.enqueue_next(session, second) == summary
    assert jobs.get(summary).operation == completion
    jobs.cancel(run)
    assert [job.id for job in jobs.claim_ready()] == [summary]
