from collections.abc import Awaitable, Callable

from ...domain.publication import PublishedEffect

RecordPublication = Callable[[PublishedEffect], Awaitable[None]]
