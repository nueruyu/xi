import re

from xi_git import validate_branch_name

from ._graphql import GraphMutation
from ._operations import MetadataAction, MetadataWrite
from ._repository_access import COMMIT_SHA, JSON_OBJECT, GitHubRepositoryAccess
from ._source import GITHUB_API_URL
from ._writes import (
    GRAPH_WRITES,
    NUMBER_PATTERN,
    REST_WRITES,
    RestWrite,
    validate_fields,
)


def _require_merge_sha(value: object) -> None:
    if not isinstance(value, str) or not re.fullmatch(COMMIT_SHA, value):
        raise ValueError("A merge requires the expected head commit SHA.")


_GRAPH_CREATE_FIELDS = {
    "headRefName": "head",
    "baseRefName": "base",
    "title": "title",
    "body": "body",
    "draft": "draft",
    "maintainerCanModify": "maintainer_can_modify",
}


class GitHubWriteRequests:
    def __init__(self, repositories: GitHubRepositoryAccess) -> None:
        self._repositories = repositories

    async def approve_graphql_creation(
        self, mutation: GraphMutation, repository: str | None
    ) -> str:
        args = mutation.inputs
        if set(args) - ({"repositoryId"} | _GRAPH_CREATE_FIELDS.keys()):
            raise ValueError("Unsupported pull request input.")
        node_id = args.get("repositoryId")
        if not isinstance(node_id, str):
            raise ValueError("Select a repository for the pull request.")
        slug = await self._repositories.resolve_repository(node_id, repository)
        await self._repositories.approve_pull_request(
            slug,
            {
                key: args[field]
                for field, key in _GRAPH_CREATE_FIELDS.items()
                if field in args
            },
        )
        return slug

    async def graphql(
        self, mutation: GraphMutation, repository: str | None
    ) -> MetadataWrite:
        spec = GRAPH_WRITES[mutation.name]
        args = mutation.inputs
        validate_fields(args, spec.fields)
        node_id = args.get(spec.target_key)
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("Select a GitHub mutation target.")
        if spec.action == "pull_request_merge":
            _require_merge_sha(args.get("expectedHeadOid"))
        if "baseRefName" in args:
            validate_branch_name(args["baseRefName"])
        if spec.target_types == ("Repository",):
            slug = await self._repositories.resolve_repository(node_id, repository)
            return MetadataWrite(slug, spec.action, mutation.name, args)
        slug, kind, number = await self._repositories.resolve_node(
            node_id, repository, spec.target_types
        )
        comment_id = node_id if kind == "IssueComment" else None
        if comment_id is not None:
            kind = await self._subject_kind(slug, number)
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
        for spec in REST_WRITES:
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
        if "base" in args:
            validate_branch_name(args["base"])
        if spec.action == "pull_request_merge":
            _require_merge_sha(args.get("sha"))
        number, comment_id, is_pull_request = await self._rest_target(
            spec, slug, number
        )
        return MetadataWrite(
            slug,
            spec.action,
            spec.operation,
            args,
            number,
            comment_id,
            is_pull_request,
        )

    async def _rest_target(
        self, spec: RestWrite, slug: str, number: int | None
    ) -> tuple[int | None, str | None, bool]:
        if spec.target == "repository":
            return None, None, False
        assert number is not None
        if spec.target == "pull_request":
            if spec.action != "pull_request_merge":
                metadata = await self._repositories.metadata(slug, f"/pulls/{number}")
                if metadata.get("number") != number:
                    raise ValueError("GitHub could not resolve the pull request.")
            return number, None, True
        comment_id = None
        if spec.target == "comment":
            number, comment_id = await self._comment_subject(slug, number)
        is_pull_request = await self._subject_kind(slug, number) == "PullRequest"
        if spec.target == "issue" and is_pull_request:
            raise ValueError("Use the pull request endpoint to edit a pull request.")
        return number, comment_id, is_pull_request

    async def _subject_kind(self, slug: str, number: int) -> str:
        issue = await self._repositories.metadata(
            slug, f"/issues/{number}"
        )
        return "PullRequest" if "pull_request" in issue else "Issue"

    async def _comment_subject(self, slug: str, comment: int) -> tuple[int, str]:
        metadata = await self._repositories.metadata(
            slug, f"/issues/comments/{comment}"
        )
        issue_url = metadata.get("issue_url")
        node_id = metadata.get("node_id")
        target = re.fullmatch(
            rf"{re.escape(GITHUB_API_URL)}/repos/{re.escape(slug)}/issues/{NUMBER_PATTERN}",
            issue_url if isinstance(issue_url, str) else "",
            re.IGNORECASE,
        )
        if target is None or not isinstance(node_id, str):
            raise ValueError("The comment is not in a registered repository.")
        return int(target[1]), node_id
