from xi_core.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi_core.domain.session import Session, SessionId


def test_session_policy_matches_only_the_owned_push_branch() -> None:
    repo = RepositorySource("xi/project")
    env = EnvironmentSpec(
        "Test",
        "python:3.11",
        (repo,),
        repository_policy='[repositories."xi/project"]\npush.other_branches="ask"',
    )
    session = Session(
        SessionId("abc"), EnvironmentId("env"), env, "Test", ""
    ).with_repository_policy('[repositories."xi/project"]\npush.session_branch="allow"')
    assert session.repository_decision(repo.slug, "push", "xi/session-abc") == "allow"
    assert (
        session.repository_decision(repo.slug, "push", "xi/session-abc-extra") == "ask"
    )
