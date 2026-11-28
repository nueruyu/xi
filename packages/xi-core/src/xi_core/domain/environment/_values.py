import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from ._repository_policy import RepositoryPolicy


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
            raise ValueError("Enter a GitHub repository as owner/name or an HTTPS URL.")

    @classmethod
    def parse(cls, value: str) -> "RepositorySource":
        value = value.strip()
        if "://" in value:
            url = urlsplit(value)
            if (
                url.scheme != "https"
                or url.netloc.lower() != "github.com"
                or url.query
                or url.fragment
            ):
                raise ValueError(
                    "Only credential-free HTTPS github.com URLs are accepted."
                )
            value = url.path.strip("/")
        return cls(value.removesuffix(".git").lower())

    @property
    def url(self) -> str:
        return f"https://github.com/{self.slug}.git"


@dataclass(frozen=True, slots=True)
class EnvironmentSpec:
    name: str
    image: str
    repositories: tuple[RepositorySource, ...]
    https_hosts: tuple[str, ...] = ()
    repository_policy: str = ""

    def __post_init__(self) -> None:
        RepositoryPolicy.parse(
            self.repository_policy, [repo.slug for repo in self.repositories]
        )
        if not self.name.strip() or not self.image.strip():
            raise ValueError("Name and image are required.")
        for host in self.https_hosts:
            labels = host.split(".")
            if (
                len(host) > 253
                or len(labels) < 2
                or labels[-1].isdigit()
                or not all(
                    re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in labels
                )
            ):
                raise ValueError(
                    "Enter exact HTTPS hostnames such as pypi.org, without URLs or wildcards."
                )
        if not self.repositories:
            raise ValueError("At least one repository is required.")
        if len(set(self.repositories)) != len(self.repositories):
            raise ValueError("A repository may only appear once.")
