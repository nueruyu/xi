from xi.application.run import GenerationPreview
from xi.composition._session_event_feed import SessionEventFeed
from xi.domain.run import RunId
from xi.domain.session import SessionId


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
        assert first.preview == second.preview == preview
        feed.publish(session, None)
        assert first.preview is None and second.preview is None
        assert not other.ready.is_set() and not history_only.ready.is_set()

    with feed.subscribe(session, True) as reconnected:
        assert reconnected.preview is None
        first.ready.clear()
        feed.publish(session, preview)
        assert not first.ready.is_set()
        assert reconnected.ready.is_set()


def test_preview_is_the_latest_transient_snapshot() -> None:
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
        assert reader.preview == latest_text

        with feed.subscribe(session, True) as reconnected:
            assert reconnected.preview == latest_text


def test_workspace_opening_is_scoped_and_restored_on_reconnect() -> None:
    feed = SessionEventFeed()
    session = SessionId("session")
    run = RunId("run")
    with (
        feed.subscribe(session, True) as reader,
        feed.subscribe(SessionId("other"), True) as other,
        feed.subscribe(session, False) as history_only,
    ):
        with feed.workspace_opening(session, run):
            assert reader.ready.is_set() and reader.opening_run == run
            assert other.opening_run is None and not other.ready.is_set()
            assert history_only.opening_run is None and not history_only.ready.is_set()
            with feed.subscribe(session, True) as reconnected:
                assert reconnected.opening_run == run
            reader.ready.clear()
        assert reader.ready.is_set() and reader.opening_run is None
        with feed.subscribe(session, True) as reconnected:
            assert reconnected.opening_run is None



def test_summary_notifications_are_scoped_and_coalesced() -> None:
    feed = SessionEventFeed()
    session = SessionId("session")
    run = RunId("run")
    with (
        feed.subscribe(session, True) as reader,
        feed.subscribe(session, False) as history_only,
        feed.subscribe(SessionId("other"), True) as other,
    ):
        feed.summary_committed(session, run)
        feed.summary_committed(session, run)
        feed.summary_committed(session)
        assert reader.summary_updates == history_only.summary_updates == {run, None}
        assert reader.ready.is_set() and history_only.ready.is_set()
        assert not other.summary_updates and not other.ready.is_set()
    with feed.subscribe(session, True) as reconnected:
        assert not reconnected.summary_updates
