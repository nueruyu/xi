from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from ..repository_access import (
    REPOSITORY_RULES,
    Decision,
    RepositoryPolicy,
    RepositoryRule,
)
from ._config import (
    DEFAULT_HTTPS_HOSTS,
    EnvironmentConfig,
    NetworkPolicy,
    WebResearchPolicy,
)

ConfigSource = Literal["default", "environment", "session"]
_DEFAULT_WEB_RESEARCH = WebResearchPolicy("public")


@dataclass(frozen=True, slots=True)
class ResolvedHttpsHost:
    host: str
    source: ConfigSource
    allowed: bool


@dataclass(frozen=True, slots=True)
class NetworkResolution:
    default_hosts: tuple[str, ...]
    environment: NetworkPolicy
    session: NetworkPolicy | None
    environment_hosts: tuple[str, ...]
    effective_hosts: tuple[str, ...]
    hosts: tuple[ResolvedHttpsHost, ...]


@dataclass(frozen=True, slots=True)
class WebResearchResolution:
    default: WebResearchPolicy
    environment: WebResearchPolicy | None
    session: WebResearchPolicy | None
    effective: WebResearchPolicy
    source: ConfigSource


@dataclass(frozen=True, slots=True)
class RepositoryRuleResolution:
    repository: str
    operation: RepositoryRule
    default: Decision
    environment: Decision | None
    session: Decision | None
    effective: Decision
    can_grant: bool
    source: ConfigSource


@dataclass(frozen=True, slots=True)
class EffectiveEnvironmentConfig:
    network: NetworkResolution
    web_research: WebResearchResolution
    repositories: tuple[RepositoryRuleResolution, ...]


def _apply_network(
    policy: NetworkPolicy,
    parent: tuple[str, ...],
    source: ConfigSource,
    sources: dict[str, ConfigSource],
) -> tuple[str, ...]:
    effective = policy.allowed_hosts(parent)
    if not policy.inherit:
        for host in parent:
            sources[host] = source
    for host in (*policy.add, *policy.remove):
        sources[host] = source
    return effective


def _resolve_network(
    default_hosts: tuple[str, ...],
    environment: NetworkPolicy,
    session: NetworkPolicy | None,
) -> NetworkResolution:
    sources: dict[str, ConfigSource] = dict.fromkeys(default_hosts, "default")
    environment_hosts = _apply_network(
        environment, default_hosts, "environment", sources
    )
    effective = (
        _apply_network(session, environment_hosts, "session", sources)
        if session is not None
        else environment_hosts
    )
    return NetworkResolution(
        default_hosts,
        environment,
        session,
        environment_hosts,
        effective,
        tuple(
            ResolvedHttpsHost(host, source, host in effective)
            for host, source in sources.items()
        ),
    )


def resolve_web_research(
    environment: EnvironmentConfig, session: EnvironmentConfig | None = None
) -> WebResearchResolution:
    inherited = environment.web_research
    override = session.web_research if session is not None else None
    source: ConfigSource = (
        "session" if override else "environment" if inherited else "default"
    )
    return WebResearchResolution(
        _DEFAULT_WEB_RESEARCH,
        inherited,
        override,
        override or inherited or _DEFAULT_WEB_RESEARCH,
        source,
    )


def _resolve_repository_rules(
    repositories: Collection[str],
    environment: EnvironmentConfig,
    session: EnvironmentConfig | None,
) -> tuple[RepositoryRuleResolution, ...]:
    policies = (
        (session.repositories, environment.repositories)
        if session is not None
        else (environment.repositories,)
    )
    results: list[RepositoryRuleResolution] = []
    for repository in repositories:
        for operation in REPOSITORY_RULES:
            default = RepositoryPolicy.default_decision(operation)
            inherited = environment.repositories.decision(repository, operation)
            override = (
                session.repositories.decision(repository, operation)
                if session is not None
                else None
            )
            decision = RepositoryPolicy.resolve_rule(repository, operation, policies)
            source: ConfigSource = (
                "session"
                if override is not None
                else "environment"
                if inherited is not None
                else "default"
            )
            results.append(
                RepositoryRuleResolution(
                    repository,
                    operation,
                    default or "ask",
                    inherited,
                    override,
                    decision or "ask",
                    decision is None,
                    source,
                )
            )
    return tuple(results)


def resolve_environment_config(
    repositories: Collection[str],
    environment: EnvironmentConfig,
    session: EnvironmentConfig | None = None,
    *,
    default_https_hosts: tuple[str, ...] = DEFAULT_HTTPS_HOSTS,
) -> EffectiveEnvironmentConfig:
    return EffectiveEnvironmentConfig(
        _resolve_network(
            default_https_hosts,
            environment.network,
            session.network if session is not None else None,
        ),
        resolve_web_research(environment, session),
        _resolve_repository_rules(repositories, environment, session),
    )
