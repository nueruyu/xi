import base64
import json
import re
import zlib
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from ...domain.publication import (
    PublicationProposal,
    PublicationTarget,
    PullRequestProposal,
    PushProposal,
    ReadProposal,
)
from ._git import host_command
from ._graphql import classify_graphql

MAX_TRANSFER = 64 << 20
_API = "https://api.github.com"
_SHA = r"[0-9a-f]{40}"
_SLUG = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
_OBJECT = TypeAdapter(dict[str, object])


class ProxyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    service: str
    method: str
    path: str = Field(max_length=8192)
    accept: str = Field(default="", max_length=512)
    protocol: str = ""
    encoding: str = ""


@dataclass(frozen=True)
class ProxyReply:
    status: int
    content_type: str
    data: bytes


def branch_name(value: object) -> str:
    if not isinstance(value, str) or not value or len(value.encode()) > 1024:
        raise ValueError("Invalid branch.")
    if (
        any(ord(c) < 32 or ord(c) == 127 or c in " ~^:?*[\\" for c in value)
        or any(
            not p or p.startswith(".") or p.endswith(".lock") for p in value.split("/")
        )
        or value.endswith(".")
        or ".." in value
        or "@{" in value
        or value.startswith("-")
    ):
        raise ValueError("Invalid branch.")
    return value


def push_update(data: bytes) -> tuple[str, str]:
    # Only one ordinary branch update can be bound to a single approval.
    if not re.fullmatch(b"[0-9a-fA-F]{4}", data[:4]):
        raise ValueError("Invalid Git update.")
    end = int(data[:4], 16)
    if end < 5 or data[end : end + 4] != b"0000":
        raise ValueError("Push one branch at a time.")
    line = data[4:end].removesuffix(b"\n")
    command, _, caps = line.partition(b"\0")
    if b"push-options" in caps.split() or b"\n" in line:
        raise ValueError("Unsupported Git push options.")
    match = re.fullmatch(rf"{_SHA} ({_SHA}) refs/heads/(.+)", command.decode())
    if match is None or match[1] == "0" * 40:
        raise ValueError("Only branch updates are enabled.")
    return branch_name(match[2]), match[1]


def _without_clone_tokens(reply: ProxyReply) -> ProxyReply:
    # A PR embeds repository objects for both its base and head.
    def metadata(pairs: list[tuple[str, object]]) -> dict[str, object]:
        return {key: value for key, value in pairs if key != "temp_clone_token"}

    if b'"temp_clone_token"' not in reply.data or "json" not in reply.content_type:
        return reply
    body = json.loads(reply.data, object_pairs_hook=metadata)
    return ProxyReply(reply.status, reply.content_type, json.dumps(body).encode())


async def github_token() -> str:
    return await host_command("gh", "auth", "token", "--hostname", "github.com")


class GitHubProxy:
    def __init__(
        self,
        repositories: Collection[str],
        authorize: Callable[[PublicationProposal], Awaitable[bool]],
        client: httpx.AsyncClient,
        token: Callable[[], Awaitable[str]] = github_token,
    ) -> None:
        self._repos = frozenset(repositories)
        self._authorize = authorize
        self._client = client
        self._token = token

    def _registered(self, slug: str) -> str:
        if slug.lower() not in self._repos:
            raise ValueError("Repository is not registered for this session.")
        return slug.lower()

    async def _approve(self, proposal: PublicationProposal) -> None:
        if not await self._authorize(proposal):
            raise PermissionError(
                "Repository policy or user decision denied this operation."
            )

    async def _read(self, slug: str) -> None:
        await self._approve(ReadProposal(PublicationTarget(self._registered(slug), "")))

    async def _send(
        self, method: str, url: str, headers: dict[str, str], data: bytes = b""
    ) -> ProxyReply:
        token = await self._token()
        if url.startswith(_API + "/"):
            headers["Authorization"] = "Bearer " + token
        else:
            auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            headers["Authorization"] = "Basic " + auth
        async with self._client.stream(
            method, url, headers=headers, content=data, follow_redirects=False
        ) as response:
            if 300 <= response.status_code < 400:
                raise ValueError("GitHub redirects are not forwarded.")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > MAX_TRANSFER:
                    raise ValueError("GitHub response exceeds the transfer limit.")
                body.extend(chunk)
            return ProxyReply(
                response.status_code,
                response.headers.get("Content-Type", "application/octet-stream"),
                bytes(body),
            )

    async def handle(self, req: ProxyRequest, data: bytes) -> ProxyReply:
        url = urlsplit(req.path)
        if (
            not req.path.startswith("/")
            or req.path.startswith("//")
            or url.scheme
            or url.netloc
            or url.fragment
            or "%" in url.path
            or "\\" in url.path
            or any(p in (".", "..") for p in url.path.split("/"))
            or len(data) > MAX_TRANSFER
        ):
            raise ValueError("Unsupported GitHub request path or encoding.")
        if req.encoding:
            if req.service != "git" or req.encoding != "gzip":
                raise ValueError("Unsupported request encoding.")
            inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
            try:
                data = inflater.decompress(data, MAX_TRANSFER + 1)
            except zlib.error as error:
                raise ValueError("Invalid Git compression.") from error
            if len(data) > MAX_TRANSFER or not inflater.eof or inflater.unused_data:
                raise ValueError("Invalid compressed Git request.")
        if req.service == "git":
            match = re.fullmatch(
                rf"/({_SLUG})\.git/(info/refs|git-upload-pack|git-receive-pack)",
                url.path,
            )
            if not match:
                raise ValueError("Unsupported Git endpoint.")
            slug = self._registered(match[1])
            endpoint = match[2]
            headers: dict[str, str] = {}
            if req.protocol == "version=2":
                headers["Git-Protocol"] = req.protocol
            if (
                req.method == "GET"
                and endpoint == "info/refs"
                and url.query in ("service=git-upload-pack", "service=git-receive-pack")
                and not data
            ):
                await self._read(slug)
            elif (
                req.method == "POST"
                and not url.query
                and endpoint in ("git-upload-pack", "git-receive-pack")
            ):
                headers["Content-Type"] = f"application/x-{endpoint}-request"
                if endpoint == "git-upload-pack":
                    await self._read(slug)
                else:
                    branch, commit = push_update(data)
                    await self._approve(
                        PushProposal(PublicationTarget(slug, branch), commit)
                    )
            else:
                raise ValueError("Unsupported Git operation.")
            return await self._send(
                req.method, "https://github.com" + req.path, headers, data
            )
        if req.service != "api":
            raise ValueError("Unknown proxy service.")
        if req.method == "POST" and req.path == "/graphql":
            if len(data) > 256 * 1024:
                raise ValueError("GitHub query exceeds the limit.")
            payload = _OBJECT.validate_json(data)
            query = payload.get("query")
            if not isinstance(query, str):
                raise ValueError("Invalid GitHub query.")
            variables = _OBJECT.validate_python(payload.get("variables") or {})
            graph = classify_graphql(query, variables)
            if graph.create is not None:
                args = graph.create
                if set(args) - {
                    "repositoryId",
                    "headRefName",
                    "baseRefName",
                    "title",
                    "body",
                    "draft",
                    "maintainerCanModify",
                }:
                    raise ValueError("Unsupported pull request input.")
                if not isinstance(args.get("repositoryId"), str):
                    raise ValueError("Select a repository for the pull request.")
                # Resolve the opaque node ID only within the registered repositories.
                for slug in sorted(self._repos):
                    response = await self._send("GET", f"{_API}/repos/{slug}", {})
                    if response.status in (403, 404):
                        continue
                    if response.status != 200:
                        raise ValueError(
                            "GitHub could not resolve the pull request repository."
                        )
                    info = _OBJECT.validate_json(response.data)
                    if info.get("node_id") == args.get("repositoryId"):
                        result = await self._create(
                            slug,
                            {
                                "head": args.get("headRefName"),
                                "base": args.get("baseRefName"),
                                "title": args.get("title"),
                                "body": args.get("body", ""),
                                "draft": args.get("draft", False),
                                "maintainer_can_modify": args.get(
                                    "maintainerCanModify", True
                                ),
                            },
                        )
                        if result.status >= 400:
                            return result
                        pr = _OBJECT.validate_json(result.data)
                        body = {
                            graph.result_key: {
                                "pullRequest": {
                                    "id": pr["node_id"],
                                    "url": pr["html_url"],
                                }
                            }
                        }
                        return ProxyReply(
                            200, "application/json", json.dumps({"data": body}).encode()
                        )
                raise ValueError("The pull request repository is not registered.")
            for slug in graph.repositories:
                await self._read(slug)
            if not graph.repositories:
                # A viewer-only query must still have a repository read grant.
                await self._read(sorted(self._repos)[0])
            return await self._send(
                "POST",
                _API + "/graphql",
                {"Content-Type": "application/json"},
                json.dumps({"query": query, "variables": variables}).encode(),
            )
        match = re.fullmatch(rf"/repos/({_SLUG})(/.*)?", url.path)
        if not match:
            raise ValueError("Use a registered GitHub repository endpoint.")
        slug = self._registered(match[1])
        path = match[2] or ""
        if req.method == "POST" and path == "/pulls" and not url.query:
            return await self._create(slug, _OBJECT.validate_json(data))
        if (
            req.method != "GET"
            or data
            or (
                path
                and not re.fullmatch(
                    r"/(?:pulls|branches|tags|commits|contents|compare|git/refs|git/ref|git/trees|git/blobs)(?:/[A-Za-z0-9_./~-]+)?",
                    path,
                )
            )
        ):
            raise ValueError("This GitHub operation is not enabled.")
        await self._read(slug)
        accept = (
            req.accept if re.fullmatch(r"[A-Za-z0-9+.,;= */_-]*", req.accept) else ""
        )
        result = await self._send(
            "GET", _API + req.path, {"Accept": accept or "application/vnd.github+json"}
        )
        if not path or re.fullmatch(r"/pulls(?:/[0-9]+)?", path):
            return _without_clone_tokens(result)
        return result

    async def _metadata(self, path: str) -> dict[str, object]:
        result = await self._send("GET", _API + path, {})
        if result.status != 200:
            raise ValueError(
                "GitHub could not resolve the repository or pushed branch."
            )
        return _OBJECT.validate_json(result.data)

    async def _create(self, slug: str, args: Mapping[str, object]) -> ProxyReply:
        raw_head = args.get("head")
        if isinstance(raw_head, str) and ":" in raw_head:
            owner, _, ref = raw_head.partition(":")
            if owner.lower() != slug.split("/", 1)[0]:
                raise ValueError("Use a head branch in the same repository.")
            raw_head = ref
        head, base = branch_name(raw_head), branch_name(args.get("base"))
        args = {**args, "head": head}
        title, body = args.get("title"), args.get("body", "")
        if not isinstance(title, str) or not title.strip() or not isinstance(body, str):
            raise ValueError("A pull request title and text body are required.")
        if set(args) - {
            "head",
            "base",
            "title",
            "body",
            "draft",
            "maintainer_can_modify",
        }:
            raise ValueError("Unsupported pull request fields.")
        for key in ("draft", "maintainer_can_modify"):
            if key in args and not isinstance(args[key], bool):
                raise ValueError("Invalid pull request option.")
        ref_path = f"/repos/{slug}/git/ref/heads/{quote(head, safe='/')}"

        async def head_sha() -> str:
            ref = await self._metadata(ref_path)
            sha = _OBJECT.validate_python(ref["object"]).get("sha")
            if not isinstance(sha, str) or not re.fullmatch(_SHA, sha):
                raise ValueError("The pull request head is unavailable.")
            return sha

        sha = await head_sha()
        await self._approve(
            PullRequestProposal(PublicationTarget(slug, head), sha, base, title, body)
        )
        if sha != await head_sha():
            raise ValueError("The remote branch changed during approval.")
        result = await self._send(
            "POST",
            f"{_API}/repos/{slug}/pulls",
            {"Content-Type": "application/json"},
            json.dumps(dict(args)).encode(),
        )
        return _without_clone_tokens(result)
