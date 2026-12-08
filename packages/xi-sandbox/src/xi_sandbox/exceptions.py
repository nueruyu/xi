class SandboxOperationError(RuntimeError):
    """A guest operation exceeded limits or could not complete reliably."""


class CommandOutputLimitExceeded(SandboxOperationError):
    """The combined stdout and stderr exceeded the requested capture budget."""


class CommandTimeoutError(SandboxOperationError):
    """Guest command admission or execution exceeded its deadline."""


class CommandTerminationError(SandboxOperationError):
    """The guest command's exit could not be confirmed."""
