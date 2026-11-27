from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager


class TransactionScope(ABC):
    @abstractmethod
    def __call__(self) -> AbstractAsyncContextManager[None]: ...
