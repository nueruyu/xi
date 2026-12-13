import base64
import json
import re
import zlib
from collections.abc import Awaitable, Callable, Collection, Mapping
from http import HTTPStatus
from typing import TypeGuard
from urllib.parse import SplitResult, quote, urlsplit
from uuid import uuid4

import httpx
from pydantic import TypeAdapter
from xi_git import parse_push_update, push_succeeded, validate_branch_name

from ._app import Access, InstallationToken
from ._graphql import GraphMutation, classify_graphql, with_pull_request_receipt
from ._operations import (
    BranchPush,
    CreatedBranch,
    CreatedPullRequest,
    CreatedTarget,
    MetadataAction,
    MetadataWrite,
    PullRequestCreation,
    RepositoryOperation,
    RepositoryRead,
)
from ._proxy_protocol import (
    GIT_SERVICE,
    GITHUB_API_SERVICE,
    MAX_TRANSFER,
    ProxyReply,
    ProxyRequest,
)
from ._source import validate_repository
from ._writes import GRAPH_WRITES, validate_fields

_API = "https://api.github.com"
_MAX_GRAPHQL_REQUEST_BYTES = 256 * 1024
_SHA = r"[0-9a-f]{40}"
_SLUG = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
_OBJECT = TypeAdapter(dict[str, object])


def _is_json_object(value: object) -> TypeGuard[dict[str, object]]:
    # Objects decoded from JSON always have string keys.
    return isinstance(value, dict)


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
        self._repos = frozenset(
            validate_repository(item).lower() for item in repositories
        )
        self._authorize = authorize
        self._client = client
        self._token = token
        self._on_created = on_created

    def _registered(self, slug: str) -> str:
        if slug.lower() not in self._repos:
            raise ValueError("Repository is not registered for this session.")
        return slug.lower()

    def _selected_repository(self, repository: str | None) -> str:
        if repository is not None:
            return self._registered(repository)
        if len(self._repos) == 1:
            return next(iter(self._repos))
        raise ValueError("Select a workspace repository for this request.")

    async def _approve(self, proposal: RepositoryOperation) -> None:
        if not await self._authorize(proposal):
            raise PermissionError(
                "Repository policy or user decision denied this operation."
            )

    async def _read(self, slug: str) -> None:
        await self._approve(RepositoryRead(self._registered(slug)))

    async def _send(
        self,
        repositories: tuple[str, ...],
        access: Access,
        method: str,
        url: str,
        headers: dict[str, str],
        data: bytes = b"",
    ) -> ProxyReply:
        token = await self._token(repositories, access)
        if url.startswith(_API + "/"):
            headers["Authorization"] = "Bearer " + token
        else:
            auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            headers["Authorization"] = "Basic " + auth
        async with self._client.stream(
            method, url, headers=headers, content=data, follow_redirects=False
        ) as response:
            if (
                HTTPStatus.MULTIPLE_CHOICES
                <= response.status_code
                < HTTPStatus.BAD_REQUEST
            ):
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
            slug = self._selected_repository(repository)
            await self._read(slug)
            return await self._send((slug,), "read", "GET", _API + "/", {})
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
        slug = self._registered(match[1])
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
            await self._read(slug)
            if url.query == "service=git-receive-pack":
                access = "push"  # GitHub may require Contents:write to advertise receive-pack.
        elif (
            req.method == "POST"
            and not url.query
            and endpoint in ("git-upload-pack", "git-receive-pack")
        ):
            headers["Content-Type"] = f"application/x-{endpoint}-request"
            if endpoint == "git-upload-pack":
                await self._read(slug)
            else:
                access = "push"
                update = parse_push_update(data)
                await self._approve(
                    BranchPush(slug, update.branch, update.commit, update.creating)
                )
                if update.creating:
                    creation = CreatedBranch(slug, update.branch)
        else:
            raise ValueError("Unsupported Git operation.")
        result = await self._send(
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
        payload = _OBJECT.validate_json(data)
        query = payload.get("query")
        if not isinstance(query, str):
            raise ValueError("Invalid GitHub query.")
        variables = _OBJECT.validate_python(payload.get("variables") or {})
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
            slug = await self._resolve_graphql_repository(node_id, repository)
            await self._approve_pr(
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
            slug, api_access = await self._approve_graph_write(mutation, repository)
            targets = (slug,)
        else:
            targets = graph.repositories
            if not targets:
                targets = (self._selected_repository(repository),)
            for slug in targets:
                await self._read(slug)
            api_access = "read"
        result = await self._send(
            targets,
            api_access,
            "POST",
            _API + "/graphql",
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

    async def _resolve_graphql_repository(
        self, node_id: str, repository: str | None
    ) -> str:
        # Resolve the opaque node ID only within the registered repositories.
        for slug in sorted(self._repos, key=lambda item: (item != repository, item)):
            try:
                await self._read(slug)
            except PermissionError:
                if len(self._repos) == 1:
                    raise
                continue
            response = await self._send(
                (slug,), "read", "GET", f"{_API}/repos/{slug}", {}
            )
            if response.status in (HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND):
                continue
            if response.status != HTTPStatus.OK:
                raise ValueError(
                    "GitHub could not resolve the pull request repository."
                )
            if _OBJECT.validate_json(response.data).get("node_id") == node_id:
                return slug
        raise ValueError("The pull request repository is not registered.")

    async def _handle_rest(
        self, req: ProxyRequest, url: SplitResult, data: bytes
    ) -> ProxyReply:
        match = re.fullmatch(rf"/repos/({_SLUG})(/.*)?", url.path)
        if not match:
            raise ValueError("Use a registered GitHub repository endpoint.")
        slug = self._registered(match[1])
        path = match[2] or ""
        if req.method == "POST" and path == "/pulls" and not url.query:
            args = _OBJECT.validate_json(data)
            # The REST creation response includes both repository representations.
            await self._read(slug)
            head = await self._approve_pr(slug, args)
            result = await self._send(
                (slug,),
                "pull_request",
                "POST",
                _API + req.path,
                {"Content-Type": "application/json"},
                json.dumps({**args, "head": head}).encode(),
            )
            if result.status == HTTPStatus.CREATED and self._on_created is not None:
                number = _OBJECT.validate_json(result.data).get("number")
                if type(number) is int and number > 0:
                    await self._on_created(CreatedPullRequest(slug, number))
            return _without_clone_tokens(result)
        if req.method != "GET" and not url.query:
            return await self._handle_rest_write(req, slug, path, data)
        if req.method != "GET" or data:
            raise ValueError("This GitHub operation is not enabled.")
        await self._read(slug)
        accept = (
            req.accept if re.fullmatch(r"[A-Za-z0-9+.,;= */_-]*", req.accept) else ""
        )
        result = await self._send(
            (slug,),
            "read",
            "GET",
            _API + req.path,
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
        body = _OBJECT.validate_json(result.data)
        payload = body.get("data")
        if not _is_json_object(payload):
            return result
        mutation_result = payload.get(mutation.response_key)
        if not _is_json_object(mutation_result):
            return result
        receipt = mutation_result.pop(receipt_key, None)
        if _is_json_object(receipt):
            number = receipt.get("number")
            if type(number) is int and number > 0:
                await self._on_created(CreatedPullRequest(slug, number))
        return ProxyReply(result.status, result.content_type, json.dumps(body).encode())

    async def _resolve_graphql_node(
        self, node_id: str, repository: str | None, types: tuple[str, ...]
    ) -> tuple[str, str, int]:
        query = """query XiTarget($id: ID!) {
          node(id: $id) {
            __typename
            ... on PullRequest { number repository { nameWithOwner } }
            ... on Issue { number repository { nameWithOwner } }
            ... on IssueComment { repository { nameWithOwner } issue { number } }
          }
        }"""
        for slug in sorted(self._repos, key=lambda item: (item != repository, item)):
            try:
                await self._read(slug)
            except PermissionError:
                continue
            response = await self._send(
                (slug,),
                "read",
                "POST",
                _API + "/graphql",
                {"Content-Type": "application/json"},
                json.dumps({"query": query, "variables": {"id": node_id}}).encode(),
            )
            if response.status != HTTPStatus.OK:
                continue
            body = _OBJECT.validate_json(response.data)
            data = body.get("data")
            if not _is_json_object(data):
                continue
            node = data.get("node")
            if not _is_json_object(node):
                continue
            kind = node.get("__typename")
            repo = node.get("repository")
            if (
                not isinstance(kind, str)
                or kind not in types
                or not _is_json_object(repo)
            ):
                continue
            name = repo.get("nameWithOwner")
            if not isinstance(name, str) or name.lower() != slug:
                continue
            subject = node.get("issue") if kind == "IssueComment" else node
            if not _is_json_object(subject):
                continue
            number = subject.get("number")
            if type(number) is int and number > 0:
                return slug, kind, number
        raise ValueError("The GitHub target is not in a registered repository.")

    async def _approve_graph_write(
        self, mutation: GraphMutation, repository: str | None
    ) -> tuple[str, Access]:
        spec = GRAPH_WRITES[mutation.name]
        assert spec is not None
        args = mutation.inputs
        validate_fields(args, spec.fields)
        node_id = args.get(spec.target_key)
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("Select a GitHub mutation target.")
        number: int | None = None
        comment_id: str | None = None
        if spec.target_types == ("Repository",):
            slug = await self._resolve_graphql_repository(node_id, repository)
            kind = "Issue"
        else:
            slug, kind, number = await self._resolve_graphql_node(
                node_id, repository, spec.target_types
            )
            if kind == "IssueComment":
                comment_id = node_id
                issue = await self._metadata(slug, f"/repos/{slug}/issues/{number}")
                kind = "PullRequest" if "pull_request" in issue else "Issue"
        if spec.action == "pull_request_merge":
            self._require_merge_sha(args.get("expectedHeadOid"))
        if "baseRefName" in args:
            validate_branch_name(args["baseRefName"])
        await self._approve(
            MetadataWrite(
                slug,
                spec.action,
                mutation.name,
                json.dumps(args, ensure_ascii=False, indent=2),
                number,
                comment_id,
            )
        )
        return slug, self._write_access(spec.action, kind)

    @staticmethod
    def _require_merge_sha(value: object) -> None:
        if not isinstance(value, str) or not re.fullmatch(_SHA, value):
            raise ValueError("A merge requires the expected head commit SHA.")

    @staticmethod
    def _write_access(action: MetadataAction, kind: str) -> Access:
        if action == "pull_request_merge":
            return "merge"
        return "pull_request" if kind == "PullRequest" else "issue"

    async def _handle_rest_write(
        self, req: ProxyRequest, slug: str, path: str, data: bytes
    ) -> ProxyReply:
        args = _OBJECT.validate_json(data) if data else {}
        number: int | None = None
        comment_id: str | None = None
        action: MetadataAction
        operation: str
        kind = "Issue"
        pr = re.fullmatch(r"/pulls/([1-9][0-9]*)(/merge)?", path)
        issue = re.fullmatch(r"/issues/([1-9][0-9]*)(/comments)?", path)
        comment = re.fullmatch(r"/issues/comments/([1-9][0-9]*)", path)
        await self._read(slug)
        if pr and req.method == "PATCH" and not pr[2]:
            number = int(pr[1])
            kind = "PullRequest"
            action, operation = "pull_request_update", "Update pull request"
            validate_fields(
                args,
                frozenset(("title", "body", "base", "state", "maintainer_can_modify")),
                required=True,
            )
            if "base" in args:
                validate_branch_name(args["base"])
            metadata = await self._metadata(slug, f"/repos/{slug}/pulls/{number}")
            if metadata.get("number") != number:
                raise ValueError("GitHub could not resolve the pull request.")
        elif pr and req.method == "PUT" and pr[2]:
            number = int(pr[1])
            kind = "PullRequest"
            action, operation = "pull_request_merge", "Merge pull request"
            validate_fields(
                args,
                frozenset(("sha", "merge_method", "commit_title", "commit_message")),
            )
            self._require_merge_sha(args.get("sha"))
        elif path == "/issues" and req.method == "POST":
            action, operation = "issue_write", "Create issue"
            validate_fields(
                args,
                frozenset(("title", "body", "labels", "assignees", "milestone")),
                required=True,
            )
        elif issue and req.method == "PATCH" and not issue[2]:
            number = int(issue[1])
            metadata = await self._metadata(slug, f"/repos/{slug}/issues/{number}")
            if "pull_request" in metadata:
                raise ValueError(
                    "Use the pull request endpoint to edit a pull request."
                )
            action, operation = "issue_write", "Update issue"
            validate_fields(
                args,
                frozenset(
                    (
                        "title",
                        "body",
                        "state",
                        "state_reason",
                        "labels",
                        "assignees",
                        "milestone",
                    )
                ),
                required=True,
            )
        elif issue and req.method == "POST" and issue[2]:
            number = int(issue[1])
            metadata = await self._metadata(slug, f"/repos/{slug}/issues/{number}")
            kind = "PullRequest" if "pull_request" in metadata else "Issue"
            action, operation = "comment_write", "Create comment"
            validate_fields(args, frozenset(("body",)), required=True)
        elif comment and req.method in ("PATCH", "DELETE"):
            metadata = await self._metadata(slug, f"/repos/{slug}{path}")
            issue_url = metadata.get("issue_url")
            node_id = metadata.get("node_id")
            target = re.fullmatch(
                rf"{re.escape(_API)}/repos/{re.escape(slug)}/issues/([1-9][0-9]*)",
                issue_url if isinstance(issue_url, str) else "",
                re.IGNORECASE,
            )
            if target is None or not isinstance(node_id, str):
                raise ValueError("The comment is not in a registered repository.")
            number, comment_id = int(target[1]), node_id
            subject = await self._metadata(slug, f"/repos/{slug}/issues/{number}")
            kind = "PullRequest" if "pull_request" in subject else "Issue"
            action = "comment_write"
            operation = "Update comment" if req.method == "PATCH" else "Delete comment"
            validate_fields(
                args,
                frozenset(("body",)) if req.method == "PATCH" else frozenset(),
                required=req.method == "PATCH",
            )
        else:
            raise ValueError("This GitHub operation is not enabled.")
        await self._approve(
            MetadataWrite(
                slug,
                action,
                operation,
                json.dumps(args, ensure_ascii=False, indent=2),
                number,
                comment_id,
            )
        )
        result = await self._send(
            (slug,),
            self._write_access(action, kind),
            req.method,
            _API + req.path,
            {"Content-Type": "application/json"},
            data,
        )
        return _without_clone_tokens(result)

    async def _metadata(self, slug: str, path: str) -> dict[str, object]:
        result = await self._send((slug,), "read", "GET", _API + path, {})
        if result.status != HTTPStatus.OK:
            raise ValueError(
                "GitHub could not resolve the repository or pushed branch."
            )
        return _OBJECT.validate_json(result.data)

    async def _approve_pr(self, slug: str, args: Mapping[str, object]) -> str:
        raw_head = args.get("head")
        if isinstance(raw_head, str) and ":" in raw_head:
            owner, _, ref = raw_head.partition(":")
            if owner.lower() != slug.split("/", 1)[0]:
                raise ValueError("Use a head branch in the same repository.")
            raw_head = ref
        head, base = (
            validate_branch_name(raw_head),
            validate_branch_name(args.get("base")),
        )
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
            ref = await self._metadata(slug, ref_path)
            sha = _OBJECT.validate_python(ref["object"]).get("sha")
            if not isinstance(sha, str) or not re.fullmatch(_SHA, sha):
                raise ValueError("The pull request head is unavailable.")
            return sha

        sha = await head_sha()
        await self._approve(PullRequestCreation(slug, head, sha, base, title, body))
        if sha != await head_sha():
            raise ValueError("The remote branch changed during approval.")
        return head
