import re
from dataclasses import dataclass

from xi_git import validate_branch_name

from ._graphql import GraphMutation
from ._operations import MetadataAction, MetadataWrite
from ._repository_access import COMMIT_SHA, JSON_OBJECT, GitHubRepositoryAccess
from ._transport import API_URL
from ._writes import GRAPH_WRITES, validate_fields


@dataclass(frozen=True, slots=True)
class RestWrite:
    method: str
    path: str
    action: MetadataAction
    operation: str
    fields: frozenset[str]
    required: bool = True


_PR_FIELDS = frozenset(("title", "body", "base", "state", "maintainer_can_modify"))
_ISSUE_FIELDS = frozenset(("title", "body", "labels", "assignees", "milestone"))
_NUMBER = r"([1-9][0-9]*)"
_REST_WRITES = (
    RestWrite(
        "PATCH",
        f"/pulls/{_NUMBER}",
        "pull_request_update",
        "Update pull request",
        _PR_FIELDS,
    ),
    RestWrite(
        "PUT",
        f"/pulls/{_NUMBER}/merge",
        "pull_request_merge",
        "Merge pull request",
        frozenset(("sha", "merge_method", "commit_title", "commit_message")),
    ),
    RestWrite("POST", "/issues", "issue_write", "Create issue", _ISSUE_FIELDS),
    RestWrite(
        "PATCH",
        f"/issues/{_NUMBER}",
        "issue_write",
        "Update issue",
        _ISSUE_FIELDS | {"state", "state_reason"},
    ),
    RestWrite(
        "POST",
        f"/issues/{_NUMBER}/comments",
        "comment_write",
        "Create comment",
        frozenset(("body",)),
    ),
    RestWrite(
        "PATCH",
        f"/issues/comments/{_NUMBER}",
        "comment_write",
        "Update comment",
        frozenset(("body",)),
    ),
    RestWrite(
        "DELETE",
        f"/issues/comments/{_NUMBER}",
        "comment_write",
        "Delete comment",
        frozenset(),
        False,
    ),
)


def _require_merge_sha(value: object) -> None:
    if not isinstance(value, str) or not re.fullmatch(COMMIT_SHA, value):
        raise ValueError("A merge requires the expected head commit SHA.")


class GitHubWriteRequests:
    def __init__(self, repositories: GitHubRepositoryAccess) -> None:
        self._repositories = repositories

    async def graphql(
        self, mutation: GraphMutation, repository: str | None
    ) -> MetadataWrite:
        spec = GRAPH_WRITES[mutation.name]
        assert spec is not None
        args = mutation.inputs
        validate_fields(args, spec.fields)
        node_id = args.get(spec.target_key)
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("Select a GitHub mutation target.")
        number: int | None = None
        comment_id: str | None = None
        kind = "Issue"
        if spec.target_types == ("Repository",):
            slug = await self._repositories.resolve_repository(node_id, repository)
        else:
            slug, kind, number = await self._repositories.resolve_node(
                node_id, repository, spec.target_types
            )
            if kind == "IssueComment":
                comment_id = node_id
                kind = await self._subject_kind(slug, number)
        if spec.action == "pull_request_merge":
            _require_merge_sha(args.get("expectedHeadOid"))
        if "baseRefName" in args:
            validate_branch_name(args["baseRefName"])
        return MetadataWrite(
            slug,
            spec.action,
            mutation.name,
            args,
            number,
            comment_id,
            kind == "PullRequest",
        )

    async def rest(
        self, method: str, slug: str, path: str, data: bytes
    ) -> MetadataWrite:
        for spec in _REST_WRITES:
            match = re.fullmatch(spec.path, path)
            if spec.method == method and match is not None:
                return await self._resolve_rest(spec, slug, match, data)
        raise ValueError("This GitHub operation is not enabled.")

    async def _resolve_rest(
        self, spec: RestWrite, slug: str, match: re.Match[str], data: bytes
    ) -> MetadataWrite:
        args = JSON_OBJECT.validate_json(data) if data else {}
        validate_fields(args, spec.fields, required=spec.required)
        await self._repositories.read(slug)
        number = int(match[1]) if match.groups() else None
        comment_id: str | None = None
        kind = "Issue"
        if spec.action in ("pull_request_update", "pull_request_merge"):
            assert number is not None
            kind = "PullRequest"
            if "base" in args:
                validate_branch_name(args["base"])
            if spec.action == "pull_request_merge":
                _require_merge_sha(args.get("sha"))
            else:
                metadata = await self._repositories.metadata(
                    slug, f"/repos/{slug}/pulls/{number}"
                )
                if metadata.get("number") != number:
                    raise ValueError("GitHub could not resolve the pull request.")
        elif spec.action == "issue_write" and number is not None:
            if await self._subject_kind(slug, number) == "PullRequest":
                raise ValueError(
                    "Use the pull request endpoint to edit a pull request."
                )
        elif spec.action == "comment_write":
            assert number is not None
            if spec.method != "POST":
                number, comment_id = await self._comment_subject(slug, number)
            kind = await self._subject_kind(slug, number)
        return MetadataWrite(
            slug,
            spec.action,
            spec.operation,
            args,
            number,
            comment_id,
            kind == "PullRequest",
        )

    async def _subject_kind(self, slug: str, number: int) -> str:
        issue = await self._repositories.metadata(
            slug, f"/repos/{slug}/issues/{number}"
        )
        return "PullRequest" if "pull_request" in issue else "Issue"

    async def _comment_subject(self, slug: str, comment: int) -> tuple[int, str]:
        metadata = await self._repositories.metadata(
            slug, f"/repos/{slug}/issues/comments/{comment}"
        )
        issue_url = metadata.get("issue_url")
        node_id = metadata.get("node_id")
        target = re.fullmatch(
            rf"{re.escape(API_URL)}/repos/{re.escape(slug)}/issues/{_NUMBER}",
            issue_url if isinstance(issue_url, str) else "",
            re.IGNORECASE,
        )
        if target is None or not isinstance(node_id, str):
            raise ValueError("The comment is not in a registered repository.")
        return int(target[1]), node_id
