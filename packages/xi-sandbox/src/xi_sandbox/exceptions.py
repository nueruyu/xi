class EnvironmentOperationError(RuntimeError):
    """A guest operation exceeded limits or could not complete reliably."""


class CommandOutputLimitExceeded(EnvironmentOperationError):
    """The combined stdout and stderr exceeded the requested capture budget."""
