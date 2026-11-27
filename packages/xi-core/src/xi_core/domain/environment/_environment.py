import re
from dataclasses import dataclass
from urllib.parse import urlsplit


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

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.image.strip():
            raise ValueError("Name and image are required.")
        if not self.repositories:
            raise ValueError("At least one repository is required.")
        if len(set(self.repositories)) != len(self.repositories):
            raise ValueError("A repository may only appear once.")


@dataclass(frozen=True, slots=True)
class Environment:
    id: str
    spec: EnvironmentSpec
