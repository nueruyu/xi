from dataclasses import dataclass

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

# Creation uses the existing dedicated branch and commit approval.
GRAPH_WRITES: dict[str, GraphWrite | None] = {
    "createPullRequest": None,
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
        "issueId",
        _ISSUE,
        "title",
        "body",
        "state",
        "stateReason",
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


def validate_fields(
    values: dict[str, object], fields: frozenset[str], *, required: bool = False
) -> None:
    if set(values) - fields or (required and not values):
        raise ValueError("Unsupported or empty GitHub write input.")
