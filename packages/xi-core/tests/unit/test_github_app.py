import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from xi_core.infrastructure.github import GitHubApp


async def test_installation_tokens_are_signed_narrowed_cached_and_renewed(
    tmp_path: Path,
) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = tmp_path / "app.pem"
    pem.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    issued: list[object] = []
    expiry = datetime.now(UTC) + timedelta(seconds=30)

    def github(req: httpx.Request) -> httpx.Response:
        assert req.url.host == "api.github.com"
        claims = jwt.decode(
            req.headers["Authorization"].removeprefix("Bearer "),
            key.public_key(),
            algorithms=["RS256"],
            issuer="xi-client",
        )
        assert claims["iat"] < claims["exp"] <= datetime.now(UTC).timestamp() + 600
        if req.method == "GET":
            assert req.url.path.startswith("/repos/example/") and req.url.path.endswith(
                "/installation"
            )
            return httpx.Response(
                200,
                json={
                    "id": 42,
                    "target_type": "Organization",
                    "permissions": {
                        "contents": "write",
                        "pull_requests": "write",
                        "issues": "write",
                        "members": "read",
                    },
                },
            )
        assert (
            req.url.path == "/app/installations/42/access_tokens"
            and req.method == "POST"
        )
        issued.append(json.loads(req.content))
        return httpx.Response(
            201,
            json={
                "token": f"installation-{len(issued)}",
                "expires_at": expiry.isoformat(),
            },
        )

    app = GitHubApp("xi-client", pem, transport=httpx.MockTransport(github))
    repos = ("example/one",)
    assert await app.token(repos, "read") == "installation-1"
    expiry += timedelta(hours=1)
    assert await app.token(repos, "read") == "installation-2"
    assert await app.token(repos, "read") == "installation-2"
    assert await app.token(repos, "push") == "installation-3"
    assert await app.token(repos, "pull_request") == "installation-4"
    assert await app.token(("example/two", "example/one"), "read") == "installation-5"
    read = {"contents": "read", "pull_requests": "read", "issues": "read"}
    assert issued == [
        {"repositories": ["one"], "permissions": read},
        {"repositories": ["one"], "permissions": read},
        {"repositories": ["one"], "permissions": {"contents": "write"}},
        {
            "repositories": ["one"],
            "permissions": {"contents": "read", "pull_requests": "write"},
        },
        {"repositories": ["one", "two"], "permissions": read},
    ]
    with pytest.raises(ValueError, match="one installation"):
        await app.token(("example/one", "other/two"), "read")


async def test_unconfigured_app_does_not_fall_back_to_ambient_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GH_TOKEN", "other-identity")
    with pytest.raises(RuntimeError, match="XI_GITHUB_APP_CLIENT_ID"):
        await GitHubApp(None, None).token(("example/one",), "read")
