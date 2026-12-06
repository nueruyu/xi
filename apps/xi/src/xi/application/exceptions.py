class NotFoundError(LookupError):
    pass


class RunToolScopeCloseError(RuntimeError):
    """Tool cleanup failed before the Run could safely be finalized."""
