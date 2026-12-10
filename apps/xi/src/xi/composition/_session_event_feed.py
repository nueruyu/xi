import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field

from ..application.run import GenerationPreview
from ..domain.run import RunId
from ..domain.session import SessionId


@dataclass(eq=False)
class SessionUpdates:
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    history_changed: bool = True
    opening_run: RunId | None = None
    preview: GenerationPreview | None = None

    def put_preview(self, preview: GenerationPreview | None) -> None:
        self.preview = preview
        self.ready.set()


class SessionEventFeed:
    def __init__(self) -> None:
        self._readers: set[SessionUpdates] = set()
        self._watchers: dict[SessionId, set[SessionUpdates]] = {}
        self._latest: dict[SessionId, GenerationPreview] = {}
        self._opening_runs: dict[SessionId, RunId] = {}

    @contextmanager
    def subscribe(
        self, session: SessionId, include_preview: bool
    ) -> Generator[SessionUpdates, None, None]:
        updates = SessionUpdates()
        self._readers.add(updates)
        if include_preview:
            self._watchers.setdefault(session, set()).add(updates)
            updates.opening_run = self._opening_runs.get(session)
            updates.preview = self._latest.get(session)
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

    @contextmanager
    def workspace_opening(
        self, session: SessionId, run: RunId
    ) -> Generator[None, None, None]:
        self._set_opening_run(session, run)
        try:
            yield
        finally:
            self._set_opening_run(session, None)

    def _set_opening_run(self, session: SessionId, run: RunId | None) -> None:
        if run is None:
            self._opening_runs.pop(session, None)
        else:
            self._opening_runs[session] = run
        for updates in self._watchers.get(session, ()):
            updates.opening_run = run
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
