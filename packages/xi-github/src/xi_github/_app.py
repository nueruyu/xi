import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Literal

import httpx
import jwt
from pydantic import BaseModel, SecretStr, ValidationError

from ._source import GITHUB_API_URL

Access = Literal["read", "push", "pull_request", "issue", "merge"]
InstallationToken = Callable[[tuple[str, ...], Access], Awaitable[str]]
_TOKEN_REFRESH_MARGIN = timedelta(minutes=1)
_JWT_CLOCK_SKEW = timedelta(seconds=60)
_JWT_LIFETIME = timedelta(minutes=9)
_APP_HTTP_TIMEOUT_SECONDS = 20

_PERMISSIONS: dict[Access, dict[str, str]] = {
    "read": {"contents": "read", "pull_requests": "read"},
    "push": {"contents": "write"},
    "pull_request": {"contents": "read", "pull_requests": "write"},
    "issue": {"contents": "read", "issues": "write"},
    "merge": {"contents": "write", "pull_requests": "write"},
}


class _Installation(BaseModel):
    id: int
    target_type: str
    permissions: dict[str, str]


class _Token(BaseModel):
    token: SecretStr
    expires_at: datetime


async def missing_app(repositories: tuple[str, ...], access: Access) -> str:
    raise RuntimeError(
        "Configure XI_GITHUB_APP_CLIENT_ID and XI_GITHUB_APP_PRIVATE_KEY_FILE on the xi server."
    )


class GitHubApp:
    """Issue installation credentials on the trusted host, scoped to one installation."""

    def __init__(
        self,
        client_id: str | None,
        private_key: Path | None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._private_key = private_key
        self._transport = transport
        self._tokens: dict[tuple[tuple[str, ...], Access], _Token] = {}

    async def token(self, repositories: tuple[str, ...], access: Access) -> str:
        if not self._client_id or not self._private_key:
            return await missing_app(repositories, access)
        slugs = tuple(sorted(set(repositories)))
        if not slugs or len({s.split("/")[0] for s in slugs}) != 1:
            raise ValueError(
                "A GitHub request must target repositories in one installation."
            )
        now = datetime.now(UTC)
        cached = self._tokens.get((slugs, access))
        if cached and cached.expires_at > now + _TOKEN_REFRESH_MARGIN:
            return cached.token.get_secret_value()
        try:
            key = await asyncio.to_thread(self._private_key.read_bytes)
            signed = jwt.encode(
                {
                    "iss": self._client_id,
                    "iat": now - _JWT_CLOCK_SKEW,
                    "exp": now + _JWT_LIFETIME,
                },
                key,
                algorithm="RS256",
            )
        except (OSError, ValueError, jwt.PyJWTError) as exc:
            raise RuntimeError(
                "Could not sign the GitHub App request. Check the server's private key."
            ) from exc
        async with httpx.AsyncClient(
            base_url=GITHUB_API_URL,
            transport=self._transport,
            timeout=_APP_HTTP_TIMEOUT_SECONDS,
            headers={
                "Authorization": "Bearer " + signed,
                "Accept": "application/vnd.github+json",
            },
        ) as client:
            response = await client.get(f"/repos/{slugs[0]}/installation")
            if response.status_code != HTTPStatus.OK:
                raise RuntimeError(
                    f"GitHub App installation lookup failed for {slugs[0]} (HTTP {response.status_code}). Check the App installation and repository selection."
                )
            try:
                installation = _Installation.model_validate_json(response.content)
                if installation.target_type not in ("Organization", "User"):
                    raise RuntimeError(
                        "Select a user or organization installation that supports repository-scoped tokens."
                    )
                permissions = dict(_PERMISSIONS[access])
                if access == "read":
                    # These optional repository grants support PR status and discussion fields.
                    for name in ("checks", "statuses", "issues", "actions"):
                        if installation.permissions.get(name) in ("read", "write"):
                            permissions[name] = "read"
                response = await client.post(
                    f"/app/installations/{installation.id}/access_tokens",
                    json={
                        "repositories": [s.split("/")[1] for s in slugs],
                        "permissions": permissions,
                    },
                )
                if response.status_code != HTTPStatus.CREATED:
                    raise RuntimeError(
                        f"GitHub App token request failed (HTTP {response.status_code}). Check the installation permissions."
                    )
                issued = _Token.model_validate_json(response.content)
            except ValidationError:
                # Token validation errors must never include the response body.
                raise RuntimeError(
                    "GitHub returned an invalid installation response."
                ) from None
        if (
            issued.expires_at.tzinfo is None
            or issued.expires_at <= now
            or not issued.token.get_secret_value()
        ):
            raise RuntimeError("GitHub returned an invalid installation token.")
        self._tokens = {
            scope: entry
            for scope, entry in self._tokens.items()
            if entry.expires_at > now
        }
        self._tokens[(slugs, access)] = issued
        return issued.token.get_secret_value()
