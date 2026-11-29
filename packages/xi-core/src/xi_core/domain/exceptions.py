class ConflictError(RuntimeError):
    """The requested operation is not allowed in the current domain state."""


class RunStoppingError(ConflictError):
    """A stop request won the race with starting a queued tool."""
