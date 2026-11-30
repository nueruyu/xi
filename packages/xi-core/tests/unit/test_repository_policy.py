import pytest
from xi_core.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi_core.domain.repository_access import RepositoryPolicy
from xi_core.domain.session import Session, SessionId


def test_session_policy_matches_only_the_owned_push_branch() -> None:
    repo = RepositorySource("xi/project")
    env = EnvironmentSpec(
        "Test",
        "python:3.11",
        (repo,),
        policy='[repositories."xi/project"]\npush.other_branches="ask"',
    )
    session = Session(
        SessionId("abc"), EnvironmentId("env"), env, "Test", ""
    ).with_policy('[repositories."xi/project"]\npush.session_branch="allow"')
    assert session.repository_decision(repo.slug, "push", "xi/session-abc") == "allow"
    assert (
        session.repository_decision(repo.slug, "push", "xi/session-abc-extra") == "ask"
    )


@pytest.mark.parametrize(
    "text",
    [
        "[",
        '[repositories."other/repo"]',
        "unknown=1",
        '[repositories."example/one"]\npush.other_branches="maybe"',
    ],
)
def test_rejects_invalid_repository_policy(text: str) -> None:
    with pytest.raises(ValueError):
        RepositoryPolicy.parse(text, ("example/one",))


def test_session_network_overrides_preserve_repository_decisions() -> None:
    repo = RepositorySource("xi/project")
    text = '[network.allowed_https_hosts]\nadd=["docs.example.org"]\nremove=["api.nuget.org"]\n[repositories."xi/project"]\nread="deny"'
    env = EnvironmentSpec("Test", "local", (repo,), text)
    session = Session(SessionId("s"), EnvironmentId("e"), env, "Test", "")
    assert (
        session.with_policy("[network.allowed_https_hosts]\nadd=[]").https_hosts
        == env.https_hosts
    )
    limited = session.with_policy(
        '[network.allowed_https_hosts]\ninherit=false\nadd=[" Mirror.Example.org ", "mirror.example.org"]'
    )
    assert limited.https_hosts == ("mirror.example.org",)
    assert limited.repository_decision(repo.slug, "read", "") == "deny"
    assert (
        session.with_policy("[network.allowed_https_hosts]\ninherit=false").https_hosts
        == ()
    )
    for rule in (
        'add="pypi.org"',
        'add=["pypi.org", 42]',
        'inherit="false"',
        'add=["*.example.org"]',
        'add=["x.example"]\nremove=["X.example"]',
        "unknown=[]",
    ):
        with pytest.raises(ValueError):
            session.with_policy("[network.allowed_https_hosts]\n" + rule)
