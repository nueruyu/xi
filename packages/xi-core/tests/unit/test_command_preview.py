import asyncio

import pytest
from xi_core.infrastructure.workbench import _command_preview as module


async def test_preview_coalesces_bursts_and_preserves_the_last_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "_INTERVAL", 0.01)
    reports: list[tuple[str, str]] = []
    updated = asyncio.Event()

    async def report(stdout: str, stderr: str) -> None:
        reports.append((stdout, stderr))
        updated.set()

    async with module.command_preview(report) as receive:
        assert receive is not None
        receive("stdout", b"a" * 10_000)
        receive("stderr", b"slow network")
        receive("stdout", b"b" * 1000)
        await asyncio.wait_for(updated.wait(), 1)
        assert reports == [("…\n" + "a" * 1048 + "b" * 1000, "slow network")]
    async with module.command_preview(report) as receive:
        assert receive is not None
        receive("stdout", b"quick command")
    assert len(reports) == 1


async def test_next_output_is_published_after_a_transient_preview_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "_INTERVAL", 0.01)
    failed = asyncio.Event()
    recovered = asyncio.Event()
    reports: list[str] = []

    async def report(stdout: str, stderr: str) -> None:
        reports.append(stdout)
        if len(reports) == 1:
            failed.set()
            raise RuntimeError("sqlite busy")
        recovered.set()

    async with module.command_preview(report) as receive:
        assert receive is not None
        receive("stdout", b"started")
        await asyncio.wait_for(failed.wait(), 1)
        receive("stdout", b" and more output")
        await asyncio.wait_for(recovered.wait(), 1)
    assert reports == ["started", "started and more output"]
