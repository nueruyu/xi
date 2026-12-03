from xi_api._session_event_feed import SessionEventFeed
from xi_core.application.run import GenerationPreview
from xi_core.domain.session import SessionId


def test_late_subscribers_get_only_the_active_preview_for_their_session() -> None:
    feed = SessionEventFeed()
    session = SessionId("session")
    preview = GenerationPreview("run", "first line")
    feed.publish(session, preview)
    with (
        feed.subscribe(session, True) as first,
        feed.subscribe(session, True) as second,
        feed.subscribe(SessionId("other"), True) as other,
        feed.subscribe(session, False) as history_only,
    ):
        assert list(first.previews) == list(second.previews) == [preview]
        for i in range(100):
            feed.publish(session, GenerationPreview("run", str(i)))
        feed.publish(session, None)
        assert len(first.previews) < 100
        assert list(first.previews)[-2:] == [GenerationPreview("run", "99"), None]
        assert list(second.previews) == list(first.previews)
        assert not other.ready.is_set() and not history_only.ready.is_set()

    with feed.subscribe(session, True) as reconnected:
        assert not reconnected.previews
        first.ready.clear()
        feed.publish(session, preview)
        assert not first.ready.is_set()
        assert reconnected.ready.is_set()
