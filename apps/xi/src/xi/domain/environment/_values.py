import re
from dataclasses import dataclass

from ..environment_config import (
    DEFAULT_HTTPS_HOSTS,
    EnvironmentConfig,
    WebResearchPolicy,
    resolve_web_research,
)


@dataclass(frozen=True, slots=True)
class EnvironmentId:
    value: str


@dataclass(frozen=True, slots=True)
class RepositorySource:
    slug: str

    def __post_init__(self) -> None:
        parts = self.slug.split("/")
        if len(parts) != 2 or any(
            not re.fullmatch(r"[a-zA-Z0-9_.-]+", part)
            or part in (".", "..", ".git")
            or part.startswith("-")
            for part in parts
        ):
            raise ValueError("Enter a repository identifier as owner/name.")


@dataclass(frozen=True, slots=True)
class EnvironmentSpec:
    name: str
    image: str
    repositories: tuple[RepositorySource, ...]
    policy: str = ""
    default_https_hosts: tuple[str, ...] = DEFAULT_HTTPS_HOSTS

    @property
    def config(self) -> EnvironmentConfig:
        return EnvironmentConfig.parse(
            self.policy, [repo.slug for repo in self.repositories]
        )

    @property
    def https_hosts(self) -> tuple[str, ...]:
        return self.config.network.allowed_hosts(self.default_https_hosts)

    @property
    def web_research(self) -> WebResearchPolicy:
        return resolve_web_research(self.config).effective

    def __post_init__(self) -> None:
        self.config.network.allowed_hosts(self.default_https_hosts)
        if not self.name.strip() or not self.image.strip():
            raise ValueError("Name and image are required.")
        if not self.repositories:
            raise ValueError("At least one repository is required.")
        if len(set(self.repositories)) != len(self.repositories):
            raise ValueError("A repository may only appear once.")
