from xi.application.history import assign_activity_id


def test_request_start_preserves_activity_and_finish_updates_the_start_group() -> None:
    assert assign_activity_id("inference_started") == 1
    assert assign_activity_id("inference_started", latest_activity_id=1) == 1
    assert (
        assign_activity_id(
            "inference_started", latest_activity_id=1, boundary_after_start=True
        )
        == 2
    )
    assert (
        assign_activity_id(
            "inference_finished",
            latest_activity_id=3,
            inference_activity_id=2,
            boundary_after_start=True,
        )
        == 2
    )


def test_message_boundary_still_splits_reasoning_and_new_tools() -> None:
    for kind in ("reasoning", "tool_call"):
        assert (
            assign_activity_id(kind, latest_activity_id=2, boundary_after_start=True)
            == 3
        )
    assert (
        assign_activity_id("tool_result", latest_activity_id=3, call_activity_id=2) == 2
    )
