import re
from dataclasses import dataclass

from ..environment_policy import (
    DEFAULT_HTTPS_HOSTS,
    EnvironmentPolicy,
    WebResearchPolicy,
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
    def parsed_policy(self) -> EnvironmentPolicy:
        return EnvironmentPolicy.parse(
            self.policy, [repo.slug for repo in self.repositories]
        )

    @property
    def https_hosts(self) -> tuple[str, ...]:
        return self.parsed_policy.allowed_hosts(self.default_https_hosts)

    @property
    def web_research(self) -> WebResearchPolicy:
        return self.parsed_policy.web_research or WebResearchPolicy("public")

    def __post_init__(self) -> None:
        self.parsed_policy.allowed_hosts(self.default_https_hosts)
        if not self.name.strip() or not self.image.strip():
            raise ValueError("Name and image are required.")
        if not self.repositories:
            raise ValueError("At least one repository is required.")
        if len(set(self.repositories)) != len(self.repositories):
            raise ValueError("A repository may only appear once.")
