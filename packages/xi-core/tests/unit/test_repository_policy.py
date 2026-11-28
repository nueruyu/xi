from xi_core.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi_core.domain.session import Session, SessionId


def test_partial_repository_overrides_and_defaults() -> None:
    first, second = RepositorySource("xi/first"), RepositorySource("xi/second")
    env = EnvironmentSpec(
        "Test",
        "python:3.11",
        (first, second),
        repository_policy='[repositories."xi/first"]\nread="deny"\npush.other_branches="ask"\ncreate_pull_request="allow"',
    )
    session = Session(
        SessionId("abc"), EnvironmentId("env"), env, "Test", ""
    ).with_repository_policy(
        '[repositories."xi/first"]\npush.session_branch="allow"\ncreate_pull_request="deny"'
    )
    own = "xi/session-abc"
    assert session.repository_decision(first.slug, "read", "") == "deny"
    assert session.repository_decision(first.slug, "push", own) == "allow"
    assert session.repository_decision(first.slug, "push", "xi/session-other") == "ask"
    assert session.repository_decision(first.slug, "pull_request", own) == "deny"
    assert session.repository_decision(second.slug, "read", "") == "allow"
    assert session.repository_decision(second.slug, "push", "main") == "deny"
    assert session.repository_decision(second.slug, "push", own) is None
    assert session.repository_decision("xi/unknown", "read", "") == "deny"
