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
        feed.publish(session, None)
        assert list(first.previews) == list(second.previews) == [preview, None]
        assert not other.ready.is_set() and not history_only.ready.is_set()

    with feed.subscribe(session, True) as reconnected:
        assert not reconnected.previews
        first.ready.clear()
        feed.publish(session, preview)
        assert not first.ready.is_set()
        assert reconnected.ready.is_set()


def test_pending_preview_snapshots_coalesce_on_each_side_of_a_clear() -> None:
    feed = SessionEventFeed()
    session = SessionId("session")
    latest_tool = GenerationPreview("run", "command: final", "shell")
    latest_text = GenerationPreview("run", "final answer")
    with feed.subscribe(session, True) as reader:
        for i in range(100):
            feed.publish(session, GenerationPreview("run", f"command: {i}", "shell"))
        feed.publish(session, latest_tool)
        feed.publish(session, None)
        feed.publish(session, GenerationPreview("run", "final"))
        feed.publish(session, latest_text)
        assert list(reader.previews) == [latest_tool, None, latest_text]

        with feed.subscribe(session, True) as reconnected:
            assert list(reconnected.previews) == [latest_text]
