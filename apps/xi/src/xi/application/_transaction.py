from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import TypeVar


class TransactionScope(ABC):
    @abstractmethod
    def __call__(self) -> AbstractAsyncContextManager[None]: ...


_T = TypeVar("_T")


class TransactionRunner(ABC):
    @abstractmethod
    async def run(self, operation: Callable[[], Awaitable[_T]]) -> _T: ...
