class GitError(RuntimeError):
    """A Git repository could not be prepared or its changes collected."""


class OutputLimitExceeded(RuntimeError):
    """The executor could not capture the requested Git output within its limit."""
