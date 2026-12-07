import logging
from uuid import uuid4

from microsandbox import Sandbox

from ._diagnostics import ProcessTrace
from .exceptions import EnvironmentOperationError


class EnvironmentState:
    """Share the live SDK handle and its validity across guest operations."""

    def __init__(self, sandbox: Sandbox, name: str | None) -> None:
        self.sandbox = sandbox
        self.name = name or uuid4().hex
        self.usable = True
        self.active = 0

    def require_usable(self) -> None:
        if not self.usable:
            raise EnvironmentOperationError(
                "guest execution state unknown; exit the environment context"
            )

    def invalidate(self, reason: str, trace: ProcessTrace) -> None:
        self.usable = False
        trace.log(
            "environment.invalidated",
            logging.WARNING,
            reason=reason,
            active=self.active,
        )

    def begin(self) -> ProcessTrace:
        self.require_usable()
        self.active += 1
        return ProcessTrace(self.name, self.active)

    def finish(self, trace: ProcessTrace) -> None:
        self.active -= 1
        trace.log("process.operation.finished", active=self.active)
