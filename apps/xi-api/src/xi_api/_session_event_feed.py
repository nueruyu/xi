import asyncio
from collections import deque
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field

from xi_core.application.run import GenerationPreview
from xi_core.domain.session import SessionId

_PREVIEW_QUEUE_LIMIT = 16


@dataclass(eq=False)
class SessionUpdates:
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    history_changed: bool = True
    previews: deque[GenerationPreview | None] = field(
        default_factory=lambda: deque(maxlen=_PREVIEW_QUEUE_LIMIT)
    )

    def put_preview(self, preview: GenerationPreview | None) -> None:
        # Coalesce pending snapshots without swallowing a clear between parts.
        if preview is not None and self.previews and self.previews[-1] is not None:
            self.previews[-1] = preview
        else:
            self.previews.append(preview)
        self.ready.set()


class SessionEventFeed:
    def __init__(self) -> None:
        self._readers: set[SessionUpdates] = set()
        self._watchers: dict[SessionId, set[SessionUpdates]] = {}
        self._latest: dict[SessionId, GenerationPreview] = {}

    @contextmanager
    def subscribe(
        self, session: SessionId, include_preview: bool
    ) -> Generator[SessionUpdates, None, None]:
        updates = SessionUpdates()
        self._readers.add(updates)
        if include_preview:
            self._watchers.setdefault(session, set()).add(updates)
            if session in self._latest:
                updates.put_preview(self._latest[session])
        try:
            yield updates
        finally:
            self._readers.remove(updates)
            if include_preview:
                watchers = self._watchers[session]
                watchers.remove(updates)
                if not watchers:
                    del self._watchers[session]

    def history_committed(self) -> None:
        for updates in self._readers:
            updates.history_changed = True
            updates.ready.set()

    def publish(self, session: SessionId, preview: GenerationPreview | None) -> None:
        if self._latest.get(session) == preview:
            return
        if preview is None:
            self._latest.pop(session, None)
        else:
            self._latest[session] = preview
        for updates in self._watchers.get(session, ()):
            updates.put_preview(preview)
