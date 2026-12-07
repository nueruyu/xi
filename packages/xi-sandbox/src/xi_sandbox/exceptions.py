class EnvironmentOperationError(RuntimeError):
    """A guest operation exceeded limits or could not complete reliably."""


class CommandOutputLimitExceeded(EnvironmentOperationError):
    """The combined stdout and stderr exceeded the requested capture budget."""


class CommandTimeoutError(EnvironmentOperationError):
    """Guest command admission or execution exceeded its deadline."""


class CommandTerminationError(EnvironmentOperationError):
    """The guest command's exit could not be confirmed."""
