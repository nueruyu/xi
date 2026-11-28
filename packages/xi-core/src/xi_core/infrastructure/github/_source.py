from urllib.parse import urlsplit

from ...domain.environment import RepositorySource


def parse_repository(value: str) -> RepositorySource:
    value = value.strip()
    if "://" in value:
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or url.netloc.lower() != "github.com"
            or url.query
            or url.fragment
        ):
            raise ValueError("Only credential-free HTTPS github.com URLs are accepted.")
        value = url.path.strip("/")
    return RepositorySource(value.removesuffix(".git").lower())


def remote_url(source: RepositorySource) -> str:
    return f"https://github.com/{source.slug}.git"
