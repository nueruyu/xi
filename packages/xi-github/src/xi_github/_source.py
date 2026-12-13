import re
from urllib.parse import urlsplit

GITHUB_URL = "https://github.com"
GITHUB_API_URL = "https://api.github.com"


def parse_repository(value: str) -> str:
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
    return validate_repository(value.removesuffix(".git").lower())


def validate_repository(slug: str) -> str:
    parts = slug.split("/")
    if len(parts) != 2 or any(
        not re.fullmatch(r"[a-zA-Z0-9_.-]+", part)
        or part in (".", "..", ".git")
        or part.startswith("-")
        for part in parts
    ):
        raise ValueError("Enter a repository identifier as owner/name.")
    return slug


def remote_url(slug: str) -> str:
    return f"{GITHUB_URL}/{validate_repository(slug)}.git"
