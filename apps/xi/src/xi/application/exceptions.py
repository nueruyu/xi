class NotFoundError(LookupError):
    pass


class RunRecoveryRequiredError(RuntimeError):
    """The Run could not safely be finalized and must remain recoverable."""
