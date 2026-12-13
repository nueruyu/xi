import json
import re
import zlib
from collections.abc import Awaitable, Callable, Collection
from dataclasses import replace
from http import HTTPStatus
from urllib.parse import SplitResult, urlsplit
from uuid import uuid4

import httpx
from xi_git import parse_push_update, push_succeeded

from ._app import Access, InstallationToken
from ._graphql import GraphMutation, classify_graphql, with_pull_request_receipt
from ._operations import (
    BranchPush,
    CreatedBranch,
    CreatedPullRequest,
    CreatedTarget,
    MetadataWrite,
    RepositoryOperation,
)
from ._proxy_protocol import (
    GIT_SERVICE,
    GITHUB_API_SERVICE,
    MAX_TRANSFER,
    ProxyReply,
    ProxyRequest,
)
from ._repository_access import JSON_OBJECT, GitHubRepositoryAccess, is_json_object
from ._transport import API_URL, GitHubTransport
from ._write_requests import GitHubWriteRequests

_MAX_GRAPHQL_REQUEST_BYTES = 256 * 1024
_SLUG = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"


def _without_clone_tokens(reply: ProxyReply) -> ProxyReply:
    # A PR embeds repository objects for both its base and head.
    def metadata(pairs: list[tuple[str, object]]) -> dict[str, object]:
        return {key: value for key, value in pairs if key != "temp_clone_token"}

    if b'"temp_clone_token"' not in reply.data or "json" not in reply.content_type:
        return reply
    body = json.loads(reply.data, object_pairs_hook=metadata)
    return ProxyReply(reply.status, reply.content_type, json.dumps(body).encode())


class GitHubProxy:
    def __init__(
        self,
        repositories: Collection[str],
        authorize: Callable[[RepositoryOperation], Awaitable[bool]],
        client: httpx.AsyncClient,
        token: InstallationToken,
        *,
        on_created: Callable[[CreatedTarget], Awaitable[None]] | None = None,
    ) -> None:
        self._transport = GitHubTransport(client, token)
        self._repositories = GitHubRepositoryAccess(
            repositories, authorize, self._transport
        )
        self._writes = GitHubWriteRequests(self._repositories)
        self._on_created = on_created

    async def handle(
        self, req: ProxyRequest, data: bytes, *, repository: str | None = None
    ) -> ProxyReply:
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
            if req.service != GIT_SERVICE or req.encoding != "gzip":
                raise ValueError("Unsupported request encoding.")
            inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
            try:
                data = inflater.decompress(data, MAX_TRANSFER + 1)
            except zlib.error as error:
                raise ValueError("Invalid Git compression.") from error
            if len(data) > MAX_TRANSFER or not inflater.eof or inflater.unused_data:
                raise ValueError("Invalid compressed Git request.")
        if req.service == GIT_SERVICE:
            return await self._handle_git(req, url, data)
        if req.service != GITHUB_API_SERVICE:
            raise ValueError("Unknown proxy service.")
        if req.method == "GET" and req.path == "/" and not data:
            slug = self._repositories.selected(repository)
            await self._repositories.read(slug)
            return await self._transport.send((slug,), "read", "GET", API_URL + "/", {})
        if req.method == "POST" and req.path == "/graphql":
            return await self._handle_graphql(data, repository)
        return await self._handle_rest(req, url, data)

    async def _handle_git(
        self, req: ProxyRequest, url: SplitResult, data: bytes
    ) -> ProxyReply:
        match = re.fullmatch(
            rf"/({_SLUG})\.git/(info/refs|git-upload-pack|git-receive-pack)",
            url.path,
        )
        if not match:
            raise ValueError("Unsupported Git endpoint.")
        slug = self._repositories.registered(match[1])
        endpoint = match[2]
        access: Access = "read"
        creation: CreatedBranch | None = None
        headers: dict[str, str] = {}
        if req.protocol == "version=2":
            headers["Git-Protocol"] = req.protocol
        if (
            req.method == "GET"
            and endpoint == "info/refs"
            and url.query in ("service=git-upload-pack", "service=git-receive-pack")
            and not data
        ):
            await self._repositories.read(slug)
            if url.query == "service=git-receive-pack":
                access = "push"  # GitHub may require Contents:write to advertise receive-pack.
        elif (
            req.method == "POST"
            and not url.query
            and endpoint in ("git-upload-pack", "git-receive-pack")
        ):
            headers["Content-Type"] = f"application/x-{endpoint}-request"
            if endpoint == "git-upload-pack":
                await self._repositories.read(slug)
            else:
                access = "push"
                update = parse_push_update(data)
                await self._repositories.approve(
                    BranchPush(slug, update.branch, update.commit, update.creating)
                )
                if update.creating:
                    creation = CreatedBranch(slug, update.branch)
        else:
            raise ValueError("Unsupported Git operation.")
        result = await self._transport.send(
            (slug,),
            access,
            req.method,
            "https://github.com" + req.path,
            headers,
            data,
        )
        if (
            creation is not None
            and self._on_created is not None
            and result.status == HTTPStatus.OK
            and push_succeeded(result.data, creation.branch)
        ):
            await self._on_created(creation)
        return result

    async def _handle_graphql(self, data: bytes, repository: str | None) -> ProxyReply:
        if len(data) > _MAX_GRAPHQL_REQUEST_BYTES:
            raise ValueError("GitHub query exceeds the limit.")
        payload = JSON_OBJECT.validate_json(data)
        query = payload.get("query")
        if not isinstance(query, str):
            raise ValueError("Invalid GitHub query.")
        variables = JSON_OBJECT.validate_python(payload.get("variables") or {})
        operation_name = payload.get("operationName")
        if operation_name is not None and not isinstance(operation_name, str):
            raise ValueError("Invalid GraphQL operation name.")
        graph = classify_graphql(query, variables, operation_name)
        mutation = graph.mutation
        receipt_key: str | None = None
        if mutation is not None and mutation.name == "createPullRequest":
            args = mutation.inputs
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
            node_id = args.get("repositoryId")
            if not isinstance(node_id, str):
                raise ValueError("Select a repository for the pull request.")
            slug = await self._repositories.resolve_repository(node_id, repository)
            await self._repositories.approve_pull_request(
                slug,
                {
                    "head": args.get("headRefName"),
                    "base": args.get("baseRefName"),
                    "title": args.get("title"),
                    "body": args.get("body", ""),
                    "draft": args.get("draft", False),
                    "maintainer_can_modify": args.get("maintainerCanModify", True),
                },
            )
            targets: tuple[str, ...]
            api_access: Access
            targets, api_access = (slug,), "pull_request"
            if self._on_created is not None:
                receipt_key = "xiReceipt" + uuid4().hex
                query = with_pull_request_receipt(query, operation_name, receipt_key)
        elif mutation is not None:
            write = await self._writes.graphql(mutation, repository)
            api_access = await self._authorize_write(write)
            targets = (write.repository,)
        else:
            targets = graph.repositories
            if not targets:
                targets = (self._repositories.selected(repository),)
            for slug in targets:
                await self._repositories.read(slug)
            api_access = "read"
        result = await self._transport.send(
            targets,
            api_access,
            "POST",
            API_URL + "/graphql",
            {"Content-Type": "application/json"},
            json.dumps(
                {
                    "query": query,
                    "variables": variables,
                    "operationName": operation_name,
                }
            ).encode(),
        )

        if receipt_key is not None and mutation is not None:
            result = await self._record_graph_creation(
                result, targets[0], mutation, receipt_key
            )
        return result

    async def _handle_rest(
        self, req: ProxyRequest, url: SplitResult, data: bytes
    ) -> ProxyReply:
        match = re.fullmatch(rf"/repos/({_SLUG})(/.*)?", url.path)
        if not match:
            raise ValueError("Use a registered GitHub repository endpoint.")
        slug = self._repositories.registered(match[1])
        path = match[2] or ""
        if req.method == "POST" and path == "/pulls" and not url.query:
            args = JSON_OBJECT.validate_json(data)
            # The REST creation response includes both repository representations.
            await self._repositories.read(slug)
            head = await self._repositories.approve_pull_request(slug, args)
            result = await self._transport.send(
                (slug,),
                "pull_request",
                "POST",
                API_URL + req.path,
                {"Content-Type": "application/json"},
                json.dumps({**args, "head": head}).encode(),
            )
            if result.status == HTTPStatus.CREATED and self._on_created is not None:
                number = JSON_OBJECT.validate_json(result.data).get("number")
                if type(number) is int and number > 0:
                    await self._on_created(CreatedPullRequest(slug, number))
            return _without_clone_tokens(result)
        if req.method != "GET" and not url.query:
            write = await self._writes.rest(req.method, slug, path, data)
            access = await self._authorize_write(write)
            result = await self._transport.send(
                (slug,),
                access,
                req.method,
                API_URL + req.path,
                {"Content-Type": "application/json"},
                json.dumps(write.changes).encode() if data else b"",
            )
            return _without_clone_tokens(result)
        if req.method != "GET" or data:
            raise ValueError("This GitHub operation is not enabled.")
        await self._repositories.read(slug)
        accept = (
            req.accept if re.fullmatch(r"[A-Za-z0-9+.,;= */_-]*", req.accept) else ""
        )
        result = await self._transport.send(
            (slug,),
            "read",
            "GET",
            API_URL + req.path,
            {"Accept": accept or "application/vnd.github+json"},
        )
        return _without_clone_tokens(result)

    async def _record_graph_creation(
        self,
        result: ProxyReply,
        slug: str,
        mutation: GraphMutation,
        receipt_key: str,
    ) -> ProxyReply:
        if result.status != HTTPStatus.OK or self._on_created is None:
            return result
        body = JSON_OBJECT.validate_json(result.data)
        payload = body.get("data")
        if not is_json_object(payload):
            return result
        mutation_result = payload.get(mutation.response_key)
        if not is_json_object(mutation_result):
            return result
        receipt = mutation_result.pop(receipt_key, None)
        if is_json_object(receipt):
            number = receipt.get("number")
            if type(number) is int and number > 0:
                await self._on_created(CreatedPullRequest(slug, number))
        return ProxyReply(result.status, result.content_type, json.dumps(body).encode())

    async def _authorize_write(self, write: MetadataWrite) -> Access:
        if write.action == "pull_request_merge":
            assert write.number is not None
            expected = write.changes.get("sha", write.changes.get("expectedHeadOid"))
            review = await self._repositories.merge_review(
                write.repository, write.number, expected
            )
            await self._repositories.approve(replace(write, merge_review=review))
            revision = await self._repositories.merge_revision(
                write.repository, write.number
            )
            if revision != (review.base_branch, review.base_commit, review.head_commit):
                raise ValueError("The pull request changed during merge approval.")
            return "merge"
        await self._repositories.approve(write)
        return "pull_request" if write.subject_is_pull_request else "issue"
