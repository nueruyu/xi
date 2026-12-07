from .exceptions import SandboxOperationError


class SandboxState:
    """Shared validity of operations against a live sandbox."""

    def __init__(self) -> None:
        self.usable = True

    def require_usable(self) -> None:
        if not self.usable:
            raise SandboxOperationError(
                "guest execution state unknown; exit the sandbox context"
            )

    def invalidate(self) -> None:
        self.usable = False
