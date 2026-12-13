import re
from collections.abc import Awaitable, Callable, Collection, Mapping
from http import HTTPStatus
from typing import TypeGuard
from urllib.parse import quote

from pydantic import TypeAdapter
from xi_git import validate_branch_name

from ._operations import (
    MergeReview,
    PullRequestCreation,
    RepositoryOperation,
    RepositoryRead,
)
from ._proxy_protocol import GRAPHQL_PATH
from ._source import validate_repository
from ._transport import GitHubTransport

COMMIT_SHA = r"[0-9a-f]{40}"
JSON_OBJECT = TypeAdapter(dict[str, object])
_MAX_REVIEW_DIFF_BYTES = 1024 * 1024
_TARGET_QUERY = """query XiTarget($id: ID!) {
  node(id: $id) {
    __typename
    ... on PullRequest { number repository { nameWithOwner } }
    ... on Issue { number repository { nameWithOwner } }
    ... on IssueComment { repository { nameWithOwner } issue { number } }
  }
}"""


def is_json_object(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _resolve_node_response(
    body: dict[str, object], slug: str, types: tuple[str, ...]
) -> tuple[str, int] | None:
    data = body.get("data")
    node = data.get("node") if is_json_object(data) else None
    if not is_json_object(node):
        return None
    kind = node.get("__typename")
    repo = node.get("repository")
    if not isinstance(kind, str) or kind not in types or not is_json_object(repo):
        return None
    name = repo.get("nameWithOwner")
    if not isinstance(name, str) or name.lower() != slug:
        return None
    subject = node.get("issue") if kind == "IssueComment" else node
    if not is_json_object(subject):
        return None
    number = subject.get("number")
    return (kind, number) if type(number) is int and number > 0 else None


class GitHubRepositoryAccess:
    def __init__(
        self,
        repositories: Collection[str],
        authorize: Callable[[RepositoryOperation], Awaitable[bool]],
        transport: GitHubTransport,
    ) -> None:
        self._repos = frozenset(
            validate_repository(item).lower() for item in repositories
        )
        self._authorize = authorize
        self._transport = transport

    def registered(self, slug: str) -> str:
        if slug.lower() not in self._repos:
            raise ValueError("Repository is not registered for this session.")
        return slug.lower()

    def selected(self, repository: str | None) -> str:
        if repository is not None:
            return self.registered(repository)
        if len(self._repos) == 1:
            return next(iter(self._repos))
        raise ValueError("Select a workspace repository for this request.")

    async def approve(self, proposal: RepositoryOperation) -> None:
        if not await self._authorize(proposal):
            raise PermissionError(
                "Repository policy or user decision denied this operation."
            )

    async def read(self, slug: str) -> None:
        await self.approve(RepositoryRead(self.registered(slug)))

    def _candidates(self, repository: str | None) -> list[str]:
        return sorted(self._repos, key=lambda item: (item != repository, item))

    async def resolve_repository(self, node_id: str, repository: str | None) -> str:
        # Resolve the opaque node ID only within the registered repositories.
        for slug in self._candidates(repository):
            try:
                await self.read(slug)
            except PermissionError:
                if len(self._repos) == 1:
                    raise
                continue
            response = await self._transport.send_api(
                (slug,), "read", "GET", f"/repos/{slug}"
            )
            if response.status in (HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND):
                continue
            if response.status != HTTPStatus.OK:
                raise ValueError(
                    "GitHub could not resolve the pull request repository."
                )
            if JSON_OBJECT.validate_json(response.data).get("node_id") == node_id:
                return slug
        raise ValueError("The pull request repository is not registered.")

    async def resolve_node(
        self, node_id: str, repository: str | None, types: tuple[str, ...]
    ) -> tuple[str, str, int]:
        for slug in self._candidates(repository):
            try:
                await self.read(slug)
            except PermissionError:
                continue
            response = await self._transport.send_api(
                (slug,),
                "read",
                "POST",
                GRAPHQL_PATH,
                body={"query": _TARGET_QUERY, "variables": {"id": node_id}},
            )
            if response.status != HTTPStatus.OK:
                continue
            target = _resolve_node_response(
                JSON_OBJECT.validate_json(response.data), slug, types
            )
            if target is not None:
                kind, number = target
                return slug, kind, number
        raise ValueError("The GitHub target is not in a registered repository.")

    async def metadata(self, slug: str, path: str) -> dict[str, object]:
        result = await self._transport.send_api(
            (slug,), "read", "GET", f"/repos/{slug}{path}"
        )
        if result.status != HTTPStatus.OK:
            raise ValueError(
                "GitHub could not resolve the repository or pushed branch."
            )
        return JSON_OBJECT.validate_json(result.data)

    async def approve_pull_request(self, slug: str, args: Mapping[str, object]) -> str:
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
        ref_path = f"/git/ref/heads/{quote(head, safe='/')}"

        async def head_sha() -> str:
            ref = await self.metadata(slug, ref_path)
            sha = JSON_OBJECT.validate_python(ref["object"]).get("sha")
            if not isinstance(sha, str) or not re.fullmatch(COMMIT_SHA, sha):
                raise ValueError("The pull request head is unavailable.")
            return sha

        sha = await head_sha()
        await self.approve(PullRequestCreation(slug, head, sha, base, title, body))
        if sha != await head_sha():
            raise ValueError("The remote branch changed during approval.")
        return head

    async def merge_revision(self, slug: str, number: int) -> tuple[str, str, str]:
        metadata = await self.metadata(slug, f"/pulls/{number}")
        if metadata.get("number") != number:
            raise ValueError("GitHub could not resolve the pull request.")
        base = JSON_OBJECT.validate_python(metadata.get("base"))
        head = JSON_OBJECT.validate_python(metadata.get("head"))
        base_branch = validate_branch_name(base.get("ref"))
        base_sha, head_sha = base.get("sha"), head.get("sha")
        if (
            not isinstance(base_sha, str)
            or not re.fullmatch(COMMIT_SHA, base_sha)
            or not isinstance(head_sha, str)
            or not re.fullmatch(COMMIT_SHA, head_sha)
        ):
            raise ValueError("The pull request revisions are unavailable.")
        return base_branch, base_sha, head_sha

    async def merge_review(
        self, slug: str, number: int, expected_head: object
    ) -> MergeReview:
        branch, base, head = await self.merge_revision(slug, number)
        if expected_head != head:
            raise ValueError(
                "The pull request head no longer matches the merge request."
            )
        reply = await self._transport.send_api(
            (slug,),
            "read",
            "GET",
            f"/repos/{slug}/compare/{base}...{head}",
            accept="application/vnd.github.diff",
        )
        if (
            reply.status != HTTPStatus.OK
            or len(reply.data) > _MAX_REVIEW_DIFF_BYTES
            or "diff" not in reply.content_type
        ):
            raise ValueError("A complete merge preview could not be loaded.")
        if (branch, base, head) != await self.merge_revision(slug, number):
            raise ValueError(
                "The pull request changed while preparing the merge review."
            )
        return MergeReview(
            branch, base, head, reply.data.decode("utf-8", errors="replace")
        )
