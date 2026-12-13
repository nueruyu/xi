import pytest
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.repository_access import RepositoryPolicy
from xi.domain.session import ManagedBranch, ManagedPullRequest, Session, SessionId


def test_session_policy_matches_only_the_owned_push_branch() -> None:
    repo = RepositorySource("xi/project")
    env = EnvironmentSpec(
        "Test",
        "python:3.11",
        (repo,),
        policy='[repositories."xi/project"]\npush.other="ask"',
    )
    session = Session(
        SessionId("abc"), EnvironmentId("env"), env, "Test", ""
    ).with_policy('[repositories."xi/project"]\npush.managed="allow"')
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
        '[repositories."example/one"]\npush.other="maybe"',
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


def test_session_web_research_inherits_and_overrides_independently() -> None:
    repo = RepositorySource("xi/project")
    env = EnvironmentSpec("Test", "local", (repo,), "[web_research]\nmode='disabled'")
    session = Session(SessionId("s"), EnvironmentId("e"), env, "Test", "")
    assert session.web_research.mode == "disabled"

    restricted = session.with_policy(
        "[web_research]\nmode='allowlist'\nallowed_hosts=['Docs.Example.org']"
    )
    assert restricted.https_hosts == session.https_hosts
    assert restricted.web_research.mode == "allowlist"
    assert restricted.web_research.allowed_hosts == ("docs.example.org",)

    offline_vm = Session(
        SessionId("s"),
        EnvironmentId("e"),
        EnvironmentSpec("Test", "local", (repo,)),
        "Test",
        "",
    ).with_policy("[network.allowed_https_hosts]\ninherit=false")
    assert offline_vm.https_hosts == ()
    assert offline_vm.web_research.mode == "public"

    for invalid in (
        "",
        "mode='unknown'",
        "mode='allowlist'",
        "mode='allowlist'\nallowed_hosts=[]",
        "mode='allowlist'\nallowed_hosts=['*.example.org']",
        "mode='disabled'\nallowed_hosts=['docs.example.org']",
    ):
        with pytest.raises(ValueError):
            session.with_policy("[web_research]\n" + invalid)


def test_managed_targets_are_explicit_and_repository_scoped() -> None:
    repo = RepositorySource("xi/project")
    other = RepositorySource("xi/other")
    session = Session(
        SessionId("s"),
        EnvironmentId("e"),
        EnvironmentSpec("Test", "local", (repo, other)),
        None,
        "",
    )
    default = ManagedBranch(repo.slug, "xi/session-s")
    branch = ManagedBranch(repo.slug, "topic")
    pr = ManagedPullRequest(repo.slug, 12)
    assert session.manages(default)
    assert session.repository_decision(repo.slug, "push", "topic") == "deny"

    session = session.with_managed_target(branch, managed=True)
    session = session.with_managed_target(pr, managed=True)
    assert session.manages(pr)
    assert session.repository_decision(repo.slug, "push", "topic") is None
    assert session.repository_decision(other.slug, "push", "topic") == "deny"
    assert not session.manages(ManagedPullRequest(other.slug, 12))

    session = session.with_managed_target(default, managed=False)
    assert session.repository_decision(repo.slug, "push", default.branch) == "deny"
    session = session.with_managed_target(branch, managed=False)
    assert session.repository_decision(repo.slug, "push", branch.branch) == "deny"
    with pytest.raises(ValueError, match="not registered"):
        session.with_managed_target(
            ManagedBranch("xi/unregistered", "topic"), managed=True
        )


def test_managed_pull_request_write_is_separate_from_merge() -> None:
    repo = RepositorySource("xi/project")
    session = Session(
        SessionId("s"),
        EnvironmentId("e"),
        EnvironmentSpec("Test", "local", (repo,)),
        None,
        "",
    ).with_managed_target(ManagedPullRequest(repo.slug, 12), managed=True)
    assert (
        session.repository_decision(repo.slug, "pull_request_update", "", number=12)
        is None
    )
    assert (
        session.repository_decision(repo.slug, "pull_request_update", "", number=13)
        == "deny"
    )
    assert (
        session.repository_decision(repo.slug, "pull_request_merge", "", number=12)
        == "deny"
    )
    assert session.repository_decision(repo.slug, "issue_write", "", number=12) is None


def test_new_remote_branch_requires_separate_permission() -> None:
    repo = RepositorySource("xi/project")
    session = Session(
        SessionId("s"),
        EnvironmentId("e"),
        EnvironmentSpec("Test", "local", (repo,)),
        None,
        "",
    ).with_policy('[repositories."xi/project"]\npush.managed="allow"')
    assert (
        session.repository_decision(repo.slug, "push", "topic", creating_branch=True)
        == "ask"
    )
    assert session.repository_permission(repo.slug, "push", "topic").may_promote
    assert (
        not session.with_policy('[repositories."xi/project"]\npush.other="deny"')
        .repository_permission(repo.slug, "push", "topic")
        .may_promote
    )
