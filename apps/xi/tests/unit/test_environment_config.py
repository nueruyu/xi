import pytest
from xi.domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from xi.domain.environment_config import (
    DEFAULT_HTTPS_HOSTS,
    EnvironmentConfig,
    resolve_environment_config,
)
from xi.domain.session import Session, SessionId

_REPOSITORY = "owner/project"


def test_resolves_default_config() -> None:
    config = EnvironmentConfig.parse("", (_REPOSITORY,))
    effective = resolve_environment_config((_REPOSITORY,), config)
    assert effective.network.effective_hosts == DEFAULT_HTTPS_HOSTS
    assert all(host.source == "default" for host in effective.network.hosts)
    assert effective.web_research.effective.mode == "public"
    assert effective.web_research.source == "default"
    rules = {rule.operation: rule for rule in effective.repositories}
    assert rules["read"].effective == "allow"
    assert rules["push.other_branches"].effective == "deny"
    assert rules["push.session_branch"].effective == "ask"
    assert rules["push.session_branch"].can_grant
    assert rules["create_pull_request"].can_grant


def test_resolves_sources_and_preserves_session_snapshot() -> None:
    environment = EnvironmentSpec(
        "Test",
        "local",
        (RepositorySource(_REPOSITORY),),
        '[network.allowed_https_hosts]\nadd=["docs.example.org"]\n'
        'remove=["old.example.org"]\n'
        '[web_research]\nmode="disabled"\n'
        '[repositories."owner/project"]\npush.session_branch="allow"\n',
        default_https_hosts=("old.example.org", "keep.example.org"),
    )
    session = Session(
        SessionId("test"), EnvironmentId("env"), environment, "Test", ""
    ).with_policy(
        '[network.allowed_https_hosts]\ninherit=false\nadd=["docs.example.org"]\n'
        '[web_research]\nmode="allowlist"\nallowed_hosts=["docs.example.org"]\n'
        '[repositories."owner/project"]\ncreate_pull_request="ask"\n'
    )
    effective = resolve_environment_config(
        (_REPOSITORY,),
        environment.config,
        session.config,
        default_https_hosts=environment.default_https_hosts,
    )
    assert effective.network.effective_hosts == session.https_hosts
    assert effective.network.environment_hosts == environment.https_hosts
    hosts = {host.host: host for host in effective.network.hosts}
    assert not hosts["old.example.org"].allowed
    assert hosts["old.example.org"].source == "environment"
    assert not hosts["keep.example.org"].allowed
    assert hosts["keep.example.org"].source == "session"
    assert hosts["docs.example.org"].allowed
    assert hosts["docs.example.org"].source == "session"
    assert effective.web_research.effective == session.web_research
    assert effective.web_research.source == "session"
    rules = {rule.operation: rule for rule in effective.repositories}
    assert rules["push.session_branch"].source == "environment"
    assert rules["push.session_branch"].effective == "allow"
    assert rules["create_pull_request"].source == "session"
    assert rules["create_pull_request"].effective == "ask"
    assert not rules["create_pull_request"].can_grant


def test_invalid_effective_network_is_rejected() -> None:
    config = EnvironmentConfig.parse(
        "[network.allowed_https_hosts]\nadd=[\"new.example.org\"]", ()
    )
    with pytest.raises(ValueError, match="effective HTTPS hosts"):
        resolve_environment_config(
            (),
            config,
            default_https_hosts=tuple(f"host{i}.example.org" for i in range(64)),
        )
