class NotFoundError(LookupError):
    pass


class RunToolScopeCloseError(RuntimeError):
    """Tool cleanup failed before the Run could safely be finalized."""


class RunRecoveryRequiredError(RuntimeError):
    """The Run could not safely be finalized and must remain recoverable."""
