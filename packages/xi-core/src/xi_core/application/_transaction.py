from contextlib import AbstractAsyncContextManager
from typing import Protocol


class TransactionScope(Protocol):
    def __call__(self) -> AbstractAsyncContextManager[None]: ...
