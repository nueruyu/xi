from dataclasses import dataclass
from typing import Literal

from ._operations import MetadataAction


@dataclass(frozen=True, slots=True)
class GraphWrite:
    action: MetadataAction
    target_key: str
    target_types: tuple[str, ...]
    fields: frozenset[str]


def _graph(
    action: MetadataAction,
    key: str,
    types: tuple[str, ...],
    *fields: str,
) -> GraphWrite:
    return GraphWrite(action, key, types, frozenset((key, "clientMutationId", *fields)))


_PR = ("PullRequest",)
_ISSUE = ("Issue",)
_SUBJECT = ("Issue", "PullRequest")
_COMMENT = ("IssueComment",)

CREATE_PULL_REQUEST_MUTATION = "createPullRequest"
GRAPH_WRITES: dict[str, GraphWrite] = {
    "updatePullRequest": _graph(
        "pull_request_update",
        "pullRequestId",
        _PR,
        "title",
        "body",
        "baseRefName",
        "state",
        "maintainerCanModify",
    ),
    "closePullRequest": _graph("pull_request_update", "pullRequestId", _PR),
    "reopenPullRequest": _graph("pull_request_update", "pullRequestId", _PR),
    "markPullRequestReadyForReview": _graph(
        "pull_request_update", "pullRequestId", _PR
    ),
    "convertPullRequestToDraft": _graph("pull_request_update", "pullRequestId", _PR),
    "mergePullRequest": _graph(
        "pull_request_merge",
        "pullRequestId",
        _PR,
        "expectedHeadOid",
        "mergeMethod",
        "commitHeadline",
        "commitBody",
    ),
    "createIssue": _graph(
        "issue_write",
        "repositoryId",
        ("Repository",),
        "title",
        "body",
        "labelIds",
        "assigneeIds",
        "milestoneId",
    ),
    "updateIssue": _graph(
        "issue_write",
        "id",
        _ISSUE,
        "title",
        "body",
        "state",
        "labelIds",
        "assigneeIds",
        "milestoneId",
    ),
    "closeIssue": _graph("issue_write", "issueId", _ISSUE, "stateReason"),
    "reopenIssue": _graph("issue_write", "issueId", _ISSUE),
    "addComment": _graph("comment_write", "subjectId", _SUBJECT, "body"),
    "updateIssueComment": _graph("comment_write", "id", _COMMENT, "body"),
    "deleteIssueComment": _graph("comment_write", "id", _COMMENT),
}


GRAPH_WRITE_MUTATIONS = frozenset(GRAPH_WRITES) | {CREATE_PULL_REQUEST_MUTATION}


@dataclass(frozen=True, slots=True)
class RestWrite:
    method: str
    path: str
    action: MetadataAction
    operation: str
    target: Literal["repository", "pull_request", "issue", "subject", "comment"]
    fields: frozenset[str]
    required: bool = True


_PR_FIELDS = frozenset(("title", "body", "base", "state", "maintainer_can_modify"))
_ISSUE_FIELDS = frozenset(("title", "body", "labels", "assignees", "milestone"))
NUMBER_PATTERN = r"([1-9][0-9]*)"
REST_WRITES = (
    RestWrite(
        "PATCH",
        f"/pulls/{NUMBER_PATTERN}",
        "pull_request_update",
        "Update pull request",
        "pull_request",
        _PR_FIELDS,
    ),
    RestWrite(
        "PUT",
        f"/pulls/{NUMBER_PATTERN}/merge",
        "pull_request_merge",
        "Merge pull request",
        "pull_request",
        frozenset(("sha", "merge_method", "commit_title", "commit_message")),
    ),
    RestWrite(
        "POST", "/issues", "issue_write", "Create issue", "repository", _ISSUE_FIELDS
    ),
    RestWrite(
        "PATCH",
        f"/issues/{NUMBER_PATTERN}",
        "issue_write",
        "Update issue",
        "issue",
        _ISSUE_FIELDS | {"state", "state_reason"},
    ),
    RestWrite(
        "POST",
        f"/issues/{NUMBER_PATTERN}/comments",
        "comment_write",
        "Create comment",
        "subject",
        frozenset(("body",)),
    ),
    RestWrite(
        "PATCH",
        f"/issues/comments/{NUMBER_PATTERN}",
        "comment_write",
        "Update comment",
        "comment",
        frozenset(("body",)),
    ),
    RestWrite(
        "DELETE",
        f"/issues/comments/{NUMBER_PATTERN}",
        "comment_write",
        "Delete comment",
        "comment",
        frozenset(),
        False,
    ),
)


def validate_fields(
    values: dict[str, object], fields: frozenset[str], *, required: bool = False
) -> None:
    if set(values) - fields or (required and not values):
        raise ValueError("Unsupported or empty GitHub write input.")
