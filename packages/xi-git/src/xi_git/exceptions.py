class GitError(RuntimeError):
    """A Git repository operation failed."""


class GitCommandError(GitError):
    """A host Git command failed with a safe diagnostic."""

    def __init__(
        self, operation: str, reason: str, *, exit_code: int | None = None
    ) -> None:
        self.operation = operation
        self.exit_code = exit_code
        self.reason = reason
        status = "" if exit_code is None else f" (exit {exit_code})"
        super().__init__(f"{operation} failed{status}. {reason}")


class OutputLimitExceeded(RuntimeError):
    """The executor could not capture the requested Git output within its limit."""
