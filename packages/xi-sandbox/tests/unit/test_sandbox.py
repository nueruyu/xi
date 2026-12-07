import asyncio
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from microsandbox import (
    ExecEventType,
    ExecHandle,
    ExecTimeoutError,
    MicrosandboxError,
    Network,
)
from microsandbox import Sandbox as NativeSandbox
from xi_sandbox import (
    CommandResult,
    Sandbox,
    SandboxConfig,
    SandboxManager,
    _process,
    execution_context,
)
from xi_sandbox import _sandbox_manager as module
from xi_sandbox.exceptions import (
    CommandTerminationError,
    CommandTimeoutError,
    SandboxOperationError,
)


def set_command_events(
    handle: MagicMock, events: AsyncIterator[SimpleNamespace]
) -> None:
    async def recv() -> SimpleNamespace | None:
        return await anext(events, None)

    handle.recv = AsyncMock(side_effect=recv)


def command_handle(
    stdout: bytes = b"", stderr: bytes = b"", code: int = 0
) -> MagicMock:
    handle = MagicMock(spec=ExecHandle)
    handle.id = "test-handle"

    async def events() -> AsyncIterator[SimpleNamespace]:
        yield SimpleNamespace(event_type=ExecEventType.STDOUT, data=stdout, code=None)
        yield SimpleNamespace(event_type=ExecEventType.STDERR, data=stderr, code=None)
        yield SimpleNamespace(event_type=ExecEventType.EXITED, data=None, code=code)

    set_command_events(handle, events())
    handle.kill = AsyncMock()
    handle.wait = AsyncMock(return_value=(code, code == 0))
    return handle


async def test_run_forwards_arguments_and_nonzero_exit() -> None:
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle(b"out", b"err", 7)
    sdk.exec_stream = AsyncMock(return_value=handle)
    result = await Sandbox(sdk).execute(
        ["printf", "a; echo unsafe"], cwd="/other/cwd", timeout=1.5
    )
    sdk.exec_stream.assert_awaited_once_with(
        "printf", ["a; echo unsafe"], cwd="/other/cwd", timeout=1.5
    )
    handle.kill.assert_not_awaited()
    assert result == CommandResult(7, b"out", b"err")


@pytest.mark.parametrize(
    "argv,timeout",
    [
        ([], 1.0),
        ([""], 1.0),
        (["x"], 0),
        (["x"], -1),
        (["x"], 601),
        (["x"], float("nan")),
    ],
)
async def test_run_rejects_invalid_parameters(argv: list[str], timeout: float) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    with pytest.raises(ValueError):
        await Sandbox(sdk).execute(argv, timeout=timeout)
    sdk.exec_stream.assert_not_called()


async def test_binary_read_chunks() -> None:
    sdk = MagicMock(spec=NativeSandbox)

    async def chunks() -> AsyncIterator[bytes]:
        payload = b"\x00\xffbinary"
        yield payload[:1]
        yield payload[1:]

    sdk.fs.read_stream = AsyncMock(return_value=chunks())
    environment = Sandbox(sdk)
    assert await environment.read("/tmp/file") == b"\x00\xffbinary"
    sdk.fs.read_stream.assert_awaited_once_with("/tmp/file")


@pytest.mark.parametrize(
    "stdout,stderr",
    [
        (b"x" * (1024 * 1024 + 1), b""),
        (b"", b"x" * (1024 * 1024 + 1)),
        (b"x" * (512 * 1024), b"y" * (512 * 1024 + 1)),
    ],
)
async def test_command_output_limit_kills_and_waits(
    stdout: bytes, stderr: bytes
) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle(stdout, stderr)
    sdk.exec_stream = AsyncMock(return_value=handle)
    with pytest.raises(
        SandboxOperationError, match="command output exceeds 1048576"
    ):
        await Sandbox(sdk).execute(["noisy"])
    handle.kill.assert_awaited_once()
    handle.wait.assert_awaited_once()


async def test_output_exact_limit_and_split_unicode() -> None:
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle(b"a" * (1024 * 1024))
    sdk.exec_stream = AsyncMock(return_value=handle)
    assert len((await Sandbox(sdk).execute(["bounded"])).stdout) == 1024 * 1024
    handle.kill.assert_not_awaited()

    async def split() -> AsyncIterator[SimpleNamespace]:
        for chunk in [b"\xe3", b"\x81\x82"]:
            yield SimpleNamespace(event_type=ExecEventType.STDOUT, data=chunk)
        yield SimpleNamespace(event_type=ExecEventType.EXITED, code=0)

    unicode_handle = command_handle()
    set_command_events(unicode_handle, split())
    sdk.exec_stream.return_value = unicode_handle
    assert (await Sandbox(sdk).execute(["unicode"])).stdout == "\u3042".encode()


@pytest.mark.parametrize(
    "mode",
    [
        "timeout",
        "cancel",
        "kill_closed",
        "cleanup_failure",
        "missing_exit",
        "spawn_failure",
    ],
)
async def test_stream_failure_and_cleanup(mode: str) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle(b"x" * (1024 * 1024 + 1))
    sdk.exec_stream = AsyncMock(return_value=handle)
    started = asyncio.Event()
    killed = asyncio.Event()

    async def pending() -> AsyncIterator[SimpleNamespace]:
        yield SimpleNamespace(
            event_type=ExecEventType.STDERR, data=b"waiting for index"
        )
        started.set()
        await killed.wait()
        yield SimpleNamespace(
            event_type=ExecEventType.STDERR, data=b"discarded during cleanup"
        )

    async def empty() -> AsyncIterator[SimpleNamespace]:
        if mode == "spawn_failure":
            yield SimpleNamespace(event_type=ExecEventType.FAILED, data=b"spawn failed")

    if mode in {"timeout", "cancel"}:
        set_command_events(handle, pending())
        handle.kill.side_effect = killed.set
    elif mode in {"missing_exit", "spawn_failure"}:
        set_command_events(handle, empty())
    elif mode == "kill_closed":
        handle.kill.side_effect = MicrosandboxError("execution_closed")
    elif mode == "cleanup_failure":
        handle.wait.side_effect = MicrosandboxError("transport failed")
    environment = Sandbox(sdk)
    if mode == "timeout":
        handle.wait.side_effect = ExecTimeoutError("native deadline")
        with pytest.raises(CommandTimeoutError, match="stderr: waiting for index"):
            await environment.execute(["sleep"], timeout=0.01)
    elif mode == "cancel":
        task = asyncio.create_task(environment.execute(["sleep"]))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        match = {
            "kill_closed": "command output exceeds",
            "cleanup_failure": "could not confirm",
            "missing_exit": "without an exit status",
            "spawn_failure": "failed to start",
        }[mode]
        with pytest.raises(SandboxOperationError, match=match):
            await environment.execute(["command"])
    if mode == "spawn_failure":
        handle.kill.assert_not_awaited()
    else:
        handle.kill.assert_awaited_once()
        handle.wait.assert_awaited_once()


@pytest.mark.parametrize("mode", ["oversize", "exact", "invalid_utf8"])
@pytest.mark.parametrize("limit", [1024 * 1024, 5 * 1024 * 1024])
async def test_file_read_limit(mode: str, limit: int) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    payload = (
        b"x" * (limit + (mode == "oversize")) if mode != "invalid_utf8" else b"\xff"
    )
    delivered = 0

    async def chunks() -> AsyncIterator[bytes]:
        nonlocal delivered
        for offset in range(0, len(payload), 65536):
            delivered += 1
            yield payload[offset : offset + 65536]
        if mode == "oversize":
            pytest.fail("should stop consuming after the limit")

    sdk.fs.read_stream = AsyncMock(return_value=chunks())
    environment = Sandbox(sdk)
    if mode in {"exact", "invalid_utf8"}:
        assert await environment.read("/file", max_bytes=limit) == payload
    else:
        with pytest.raises(SandboxOperationError, match="configured read limit"):
            await environment.read("/file", max_bytes=limit)
    assert delivered <= limit // 65536 + 1


@pytest.mark.parametrize("failure", ["none", "body", "create"])
async def test_temporary_sandbox_lifecycle(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    sdk.__aenter__ = AsyncMock(return_value=sdk)
    sdk.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock()
    factory.create = AsyncMock(return_value=sdk)
    if failure == "create":
        factory.create.side_effect = RuntimeError("creation failed")
    monkeypatch.setattr(module, "NativeSandbox", factory)

    async def use() -> None:
        async with SandboxManager.temporary(SandboxConfig("trusted-image")) as sandbox:
            assert isinstance(sandbox, Sandbox)
            if failure == "body":
                raise RuntimeError("body failed")

    if failure == "none":
        await use()
    else:
        with pytest.raises(RuntimeError):
            await use()
    if failure == "create":
        sdk.__aexit__.assert_not_awaited()
    else:
        sdk.__aexit__.assert_awaited_once()
    assert factory.create.call_args.args[0].startswith("xi-")
    assert factory.create.call_args.kwargs == {
        "image": "trusted-image",
        "cpus": 2,
        "memory": 1024,
        "network": Network.none(),
        "vsock": None,
        "env": None,
    }


async def test_basic_guest_operations(tmp_path: Path) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    sdk.fs.write = AsyncMock()
    sdk.fs.mkdir = AsyncMock()
    sdk.fs.copy_from_host = AsyncMock()
    environment = Sandbox(sdk)
    await environment.mkdir("/unrelated/directory")
    await environment.write("/tmp/binary", b"\x00\xff")
    await environment.copy_from_host(tmp_path / "archive.tar", "/tmp/source.tar")
    sdk.fs.write.assert_awaited_once_with("/tmp/binary", b"\x00\xff")
    sdk.fs.mkdir.assert_awaited_once_with("/unrelated/directory")
    sdk.fs.copy_from_host.assert_awaited_once_with(
        str(tmp_path / "archive.tar"), "/tmp/source.tar"
    )


@pytest.mark.parametrize("limit", [0, -1, 5 * 1024 * 1024 + 1])
async def test_invalid_read_limit(limit: int) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    with pytest.raises(ValueError, match="read limit"):
        await Sandbox(sdk).read("/file", max_bytes=limit)
    sdk.fs.read_stream.assert_not_called()


async def test_late_admission_handle_is_terminated() -> None:
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle()

    async def admit(*_args: object, **_kwargs: object) -> MagicMock:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            return handle
        raise AssertionError("unreachable")

    sdk.exec_stream = AsyncMock(side_effect=admit)
    with pytest.raises(CommandTimeoutError, match="guest command exceeded"):
        await asyncio.wait_for(
            Sandbox(sdk).execute(["sleep"], timeout=0.01), timeout=1
        )
    handle.kill.assert_awaited_once()
    handle.wait.assert_awaited_once()


@pytest.mark.parametrize("operation", ["timeout", "cancel", "transport_failure"])
async def test_admission_failure_invalidates_sandbox(
    operation: str, tmp_path: Path
) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    started = asyncio.Event()

    async def admit(*_args: object, **_kwargs: object) -> MagicMock:
        started.set()
        if operation == "transport_failure":
            raise MicrosandboxError("admission connection lost")
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    sdk.exec_stream = AsyncMock(side_effect=admit)
    environment = Sandbox(sdk)
    if operation == "timeout":
        with pytest.raises(CommandTimeoutError, match="admission.*state unknown"):
            await asyncio.wait_for(
                environment.execute(["sleep"], timeout=0.01), timeout=1
            )
    elif operation == "cancel":
        task = asyncio.create_task(environment.execute(["sleep"]))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        with pytest.raises(MicrosandboxError, match="admission connection"):
            await environment.execute(["sleep"])
    for awaitable in [
        environment.execute(["again"]),
        environment.read("/file"),
        environment.write("/file", b"x"),
        environment.mkdir("/dir"),
        environment.copy_from_host(tmp_path / "source", "/file"),
    ]:
        with pytest.raises(SandboxOperationError, match="state unknown"):
            await awaitable
    assert sdk.exec_stream.await_count == 1
    sdk.fs.read_stream.assert_not_called()
    sdk.fs.write.assert_not_called()


async def test_admission_timeout_still_exits_sdk_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    sdk.__aenter__ = AsyncMock(return_value=sdk)
    sdk.__aexit__ = AsyncMock(return_value=False)

    async def admit(*_args: object, **_kwargs: object) -> MagicMock:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    sdk.exec_stream = AsyncMock(side_effect=admit)
    factory = MagicMock()
    factory.create = AsyncMock(return_value=sdk)
    monkeypatch.setattr(module, "NativeSandbox", factory)
    with pytest.raises(CommandTimeoutError, match="admission"):
        async with SandboxManager.temporary(SandboxConfig("test-image")) as environment:
            await asyncio.wait_for(
                environment.execute(["sleep"], timeout=0.01), timeout=1
            )
    sdk.__aexit__.assert_awaited_once()


async def test_binary_command_result_and_custom_output_limit() -> None:
    sdk = MagicMock(spec=NativeSandbox)
    payload = b"\x00\xff" * (1024 * 1024)
    handle = command_handle(payload, b"\x80")
    sdk.exec_stream = AsyncMock(side_effect=[command_handle(payload, b"\x80"), handle])
    result = await Sandbox(sdk).execute(
        ["binary"], max_output_bytes=len(payload) + 1
    )
    assert result == CommandResult(0, payload, b"\x80")
    with pytest.raises(SandboxOperationError, match="2097152 byte limit"):
        await Sandbox(sdk).execute(["binary"], max_output_bytes=len(payload))
    handle.kill.assert_awaited_once()
    handle.wait.assert_awaited_once()


@pytest.mark.parametrize("limit", [0, -1, 5 * 1024 * 1024 + 1])
async def test_invalid_output_limit(limit: int) -> None:
    sdk = MagicMock(spec=NativeSandbox)
    with pytest.raises(ValueError, match="output limit"):
        await Sandbox(sdk).execute(["binary"], max_output_bytes=limit)
    sdk.exec_stream.assert_not_called()


async def test_temporary_sandbox_passes_trusted_resource_and_network_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from microsandbox import Action, Destination, NetworkPolicy, Protocol, Rule

    sdk = MagicMock(spec=NativeSandbox)
    sdk.__aenter__ = AsyncMock(return_value=sdk)
    sdk.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock()
    factory.create = AsyncMock(return_value=sdk)
    monkeypatch.setattr(module, "NativeSandbox", factory)
    policy = Network(
        policy=NetworkPolicy(
            default_ingress=Action.DENY,
            rules=(
                *Rule.allow_dns(),
                Rule.allow(
                    destination=Destination.domain("registry.npmjs.org"),
                    protocol=Protocol.TCP,
                    port=443,
                ),
            ),
        )
    )
    async with SandboxManager.temporary(
        SandboxConfig("node-image", cpus=4, memory_mib=2048, network=policy)
    ):
        pass
    assert factory.create.call_args.kwargs == {
        "image": "node-image",
        "cpus": 4,
        "memory": 2048,
        "network": policy,
        "vsock": None,
        "env": None,
    }
    sdk.__aexit__.assert_awaited_once()


async def test_managed_process_exchanges_bytes_and_stops_on_cancellation() -> None:
    sandbox = MagicMock(spec=NativeSandbox)
    handle = command_handle(b"response", b"diagnostic")
    sink = AsyncMock()
    handle.take_stdin.return_value = sink
    sandbox.exec_stream = AsyncMock(return_value=handle)
    received = asyncio.Event()

    async def run() -> None:
        async with Sandbox(sandbox).open_process(
            ["echo-service", "--stdio"]
        ) as process:
            await process.write(b"request")
            assert await anext(process.stdout) == b"response"
            received.set()
            await asyncio.Future()

    task = asyncio.create_task(run())
    async with asyncio.timeout(5):
        await received.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    sink.write.assert_awaited_once_with(b"request")
    sink.close.assert_awaited_once()
    handle.kill.assert_awaited_once()
    handle.wait.assert_awaited_once()


@pytest.mark.parametrize("interrupt", ["deadline", "cancel"])
async def test_in_flight_exit_is_not_lost_when_the_caller_stops_waiting(
    interrupt: str,
) -> None:
    sandbox = MagicMock(spec=NativeSandbox)
    handle = command_handle()
    next_read = asyncio.Event()
    deliver_exit = asyncio.Event()

    async def events() -> AsyncIterator[SimpleNamespace]:
        yield SimpleNamespace(event_type=ExecEventType.STDERR, data=b"waiting")
        # The stream owns the terminal event before Python can receive it.
        next_read.set()
        await deliver_exit.wait()
        yield SimpleNamespace(event_type=ExecEventType.EXITED, code=137)

    async def kill() -> None:
        deliver_exit.set()

    set_command_events(handle, events())
    handle.kill.side_effect = kill
    handle.wait.side_effect = MicrosandboxError("exec session ended without exit event")
    sandbox.exec_stream = AsyncMock(side_effect=[handle, command_handle(b"next")])
    environment = Sandbox(sandbox)

    async with asyncio.timeout(3):
        task = asyncio.create_task(
            environment.execute(
                ["long-running"], timeout=0.2 if interrupt == "deadline" else 2
            )
        )
        await next_read.wait()

        if interrupt == "deadline":
            with pytest.raises(CommandTimeoutError, match="stderr: waiting"):
                await task
        else:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        assert (await environment.execute(["next"])).stdout == b"next"


async def test_managed_process_can_read_to_natural_exit() -> None:
    sandbox = MagicMock(spec=NativeSandbox)
    finished = command_handle(b"response", b"diagnostic")
    finished.take_stdin.return_value = AsyncMock()
    finished.wait.side_effect = MicrosandboxError(
        "exec session ended without exit event"
    )
    sandbox.exec_stream = AsyncMock(side_effect=[finished, command_handle(b"next")])
    environment = Sandbox(sandbox)

    async with environment.open_process(["short-lived"]) as process:
        assert b"".join([chunk async for chunk in process.stdout]) == b"response"

    assert (await environment.execute(["next"])).stdout == b"next"


async def test_streamed_command_has_no_in_memory_output_limit() -> None:
    stdout = b"x" * (6 * 1024 * 1024)
    handle = command_handle(stdout, b"diagnostic", code=7)
    sdk = MagicMock(spec=NativeSandbox)
    sdk.exec_stream = AsyncMock(return_value=handle)
    output = AsyncMock()
    code = await Sandbox(sdk).execute_stream(["build"], on_output=output)
    assert code == 7
    output.assert_any_await("stdout", stdout)
    output.assert_any_await("stderr", b"diagnostic")
    handle.kill.assert_not_awaited()


@pytest.mark.parametrize("phase", ["kill", "pending_recv", "wait"])
async def test_termination_diagnostics_preserve_original_failure(
    phase: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="xi_sandbox")
    monkeypatch.setattr(_process, "_TERMINATION_TIMEOUT_SECONDS", 0.05)
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle()
    sdk.exec_stream = AsyncMock(return_value=handle)
    entered = asyncio.Event()

    async def blocked() -> None:
        await asyncio.Event().wait()

    async def events() -> AsyncIterator[SimpleNamespace]:
        yield SimpleNamespace(
            event_type=ExecEventType.STARTED, pid=42, data=None, code=None
        )
        yield SimpleNamespace(event_type=ExecEventType.STDOUT, data=b"private-output")
        entered.set()
        await asyncio.Event().wait()

    if phase == "wait":
        handle = command_handle(b"private-output")
        sdk.exec_stream = AsyncMock(return_value=handle)
        handle.wait.side_effect = blocked
    else:
        set_command_events(handle, events())
        if phase == "kill":
            handle.kill.side_effect = blocked

    async def receive(_name: str, _data: bytes) -> None:
        if phase == "wait":
            raise ValueError("private-error")

    environment = Sandbox(sdk, sandbox_name="test-sandbox")
    with execution_context("caller-execution"):
        if phase == "wait":
            with pytest.raises(CommandTerminationError):
                await environment.execute_stream(
                    ["sh", "-c", "private-command"], on_output=receive
                )
        else:
            task = asyncio.create_task(
                environment.execute_stream(
                    ["sh", "-c", "private-command"], on_output=receive
                )
            )
            await entered.wait()
            task.cancel()
            with pytest.raises(CommandTerminationError):
                await task

    assert "process.termination.failed" in caplog.text
    assert f"phase={phase}" in caplog.text
    assert "correlation=caller-execution" in caplog.text
    assert "sandbox=test-sandbox" in caplog.text
    assert "TimeoutError" in caplog.text
    assert "sandbox.invalidated" in caplog.text
    assert ("process.failed" if phase == "wait" else "process.cancelled") in caplog.text
    assert "private-command" not in caplog.text
    assert "private-output" not in caplog.text
    if phase == "wait":
        assert "private-error" in caplog.text
    with pytest.raises(SandboxOperationError, match="state unknown"):
        await environment.read("/file")


async def test_parallel_commands_keep_their_own_diagnostics(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="xi_sandbox")
    sdk = MagicMock(spec=NativeSandbox)
    barrier = asyncio.Barrier(2)

    def make_handle(name: str, pid: int) -> MagicMock:
        handle = command_handle()
        handle.id = name

        async def events() -> AsyncIterator[SimpleNamespace]:
            yield SimpleNamespace(event_type=ExecEventType.STARTED, pid=pid)
            await barrier.wait()
            yield SimpleNamespace(event_type=ExecEventType.EXITED, code=0)

        set_command_events(handle, events())
        return handle

    handles = {
        "first": make_handle("handle-one", 41),
        "second": make_handle("handle-two", 42),
    }

    async def admit(
        name: str, _args: list[str], **_kwargs: object
    ) -> MagicMock:
        return handles[name]

    sdk.exec_stream = AsyncMock(side_effect=admit)
    env = Sandbox(sdk, sandbox_name="shared-vm")

    async def execute(name: str) -> CommandResult:
        with execution_context(name):
            return await env.execute([name])

    async with asyncio.timeout(3):
        assert await asyncio.gather(execute("first"), execute("second")) == [
            CommandResult(0, b"", b""),
            CommandResult(0, b"", b""),
        ]

    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "process.exited" in line
        and "correlation=first" in line
        and "handle=handle-one" in line
        and "pid=41" in line
        for line in messages
    )
    assert any(
        "process.exited" in line
        and "correlation=second" in line
        and "handle=handle-two" in line
        and "pid=42" in line
        for line in messages
    )
    assert any("active_commands=2" in line for line in messages)


async def test_diagnostics_distinguish_managed_processes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="xi_sandbox")
    sdk = MagicMock(spec=NativeSandbox)
    relay = command_handle()
    relay.id = "relay"
    relay.take_stdin.return_value = AsyncMock()
    sdk.exec_stream = AsyncMock(side_effect=[relay, command_handle()])
    sandbox = Sandbox(sdk, sandbox_name="shared-vm")

    async with sandbox.open_process(["relay"]):
        await sandbox.execute(["command"])

    assert any(
        "process.requested" in record.getMessage()
        and "kind=command" in record.getMessage()
        and "active_commands=1" in record.getMessage()
        and "active_managed=1" in record.getMessage()
        for record in caplog.records
    )


async def test_native_error_message_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="xi_sandbox")
    sdk = MagicMock(spec=NativeSandbox)
    handle = command_handle(b"output")
    handle.wait.side_effect = MicrosandboxError("transport disconnected")
    sdk.exec_stream = AsyncMock(return_value=handle)

    async def reject(_name: str, _data: bytes) -> None:
        raise ValueError("capture failed")

    with pytest.raises(CommandTerminationError):
        await Sandbox(sdk).execute_stream(["command"], on_output=reject)

    assert "capture failed" in caplog.text
    assert "transport disconnected" in caplog.text
    assert "phase=wait" in caplog.text
