"""Classify GitHub CLI requests before using the host credential."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from graphql import GraphQLError, OperationType, parse, value_from_ast_untyped
from graphql.language import (
    FieldNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    InlineFragmentNode,
    OperationDefinitionNode,
    SelectionSetNode,
)
from pydantic import TypeAdapter


@dataclass(frozen=True)
class GraphRequest:
    repositories: tuple[str, ...]
    create: dict[str, object] | None = None
    result_key: str = "createPullRequest"


# A read can expand within a pull request. References to a person, repository
# or organization may expose only the identity returned alongside that PR.
_IDENTITY = set(
    "id databaseId login name nameWithOwner url avatarUrl __typename".split()
)
_SCALARS = set(
    """
id databaseId number title body bodyText bodyHTML url permalink login name nameWithOwner
sshUrl isPrivate isArchived isFork hasIssuesEnabled hasProjectsEnabled hasWikiEnabled
viewerPermission viewerCanPush viewerCanUpdate viewerCanSubscribe viewerDidAuthor
viewerSubscription viewerCanMergeAsAdmin viewerMergeBodyText viewerMergeHeadlineText
merged closed locked state isDraft createdAt updatedAt closedAt mergedAt
headRefName headRefOid baseRefName baseRefOid isCrossRepository maintainerCanModify
mergeable mergeStateStatus reviewDecision additions deletions changedFiles
totalCount hasNextPage hasPreviousPage endCursor startCursor oid abbreviatedOid
avatarUrl __typename color description path changeType committedDate authoredDate
messageHeadline messageBody message email conclusion status context targetUrl
completedAt startedAt detailsUrl workflowName isBot authorAssociation submittedAt
resourcePath allowsRebaseMerge allowsSquashMerge allowsMergeCommit deleteBranchOnMerge
mergeCommitAllowed squashMergeAllowed rebaseMergeAllowed defaultMergeMethod
content dueOn includesCreatedEdit isMinimized minimizedReason authorEmail commitBody commitHeadline mergeMethod enabledAt slug
isInMergeQueue isMergeQueueEnabled canBeRebased viewerCanEditFiles mergeQueueEntry
""".split()
)
_OBJECTS = set(
    """
pullRequest pullRequests ref refs target commits commit parents files labels
assignees milestone comments reviews latestReviews latestOpinionatedReviews
reviewRequests requestedReviewer reviewThreads participants reactionGroups users
nodes edges node pageInfo mergedBy mergeCommit potentialMergeCommit headRef baseRef
statusCheckRollup contexts checkSuite checkRun statusContexts author committer
autoMergeRequest enabledBy defaultBranchRef workflowRun workflow projectCards projectItems project column fieldValueByName
""".split()
)
_IDENTITIES = {
    "author",
    "user",
    "committer",
    "mergedBy",
    "enabledBy",
    "owner",
    "headRepositoryOwner",
}
_REPOSITORIES = {"parent", "headRepository", "baseRepository", "repository"}


def classify_graphql(query: str, variables: dict[str, object]) -> GraphRequest:
    try:
        document = parse(query, max_tokens=16000)
    except (GraphQLError, RecursionError) as error:
        raise ValueError("Invalid GraphQL document.") from error
    operations = [
        item
        for item in document.definitions
        if isinstance(item, OperationDefinitionNode)
    ]
    fragments = {
        item.name.value: item
        for item in document.definitions
        if isinstance(item, FragmentDefinitionNode)
    }
    if len(operations) != 1:
        raise ValueError("Select one GraphQL operation.")
    op = operations[0]
    budget = 16000

    def fields(
        selection: SelectionSetNode, seen: frozenset[str] = frozenset()
    ) -> Iterator[FieldNode]:
        nonlocal budget
        for item in selection.selections:
            budget -= 1
            if budget < 0:
                raise ValueError("GraphQL selection is too large.")
            if isinstance(item, FieldNode):
                yield item
            elif isinstance(item, InlineFragmentNode):
                yield from fields(item.selection_set, seen)
            elif isinstance(item, FragmentSpreadNode):
                name = item.name.value
                if name in seen or name not in fragments:
                    raise ValueError("Invalid GraphQL fragment.")
                yield from fields(fragments[name].selection_set, seen | {name})

    def arguments(field: FieldNode) -> Mapping[str, object]:
        return {
            a.name.value: value_from_ast_untyped(a.value, variables)
            for a in field.arguments
        }

    def check(selection: SelectionSetNode, context: str, depth: int = 0) -> None:
        if depth > 32:
            raise ValueError("GraphQL selection is too deep.")
        for field in fields(selection):
            name = field.name.value
            children = field.selection_set
            if context == "viewer":
                allowed = name == "login" and children is None
            elif context == "reviewer" and name == "organization" and children:
                check(children, "identity", depth + 1)
                allowed = True
            elif context in ("identity", "reviewer"):
                allowed = name in (_IDENTITY | {"slug"}) and children is None
            elif context == "related":
                allowed = (
                    name
                    in (
                        _IDENTITY
                        | {
                            "viewerPermission",
                            "isPrivate",
                            "sshUrl",
                            "description",
                            "hasWikiEnabled",
                            "hasIssuesEnabled",
                        }
                    )
                    and children is None
                )
                if children and name in ("owner", "defaultBranchRef"):
                    check(children, "identity", depth + 1)
                    allowed = True
            elif children:
                allowed = name in _OBJECTS | _IDENTITIES | _REPOSITORIES
                if allowed:
                    child = (
                        "reviewer"
                        if name == "requestedReviewer"
                        else "related"
                        if name in _REPOSITORIES
                        else "identity"
                        if name in _IDENTITIES
                        else "pull"
                    )
                    check(children, child, depth + 1)
            else:
                allowed = name in _SCALARS
            if not allowed:
                raise ValueError(f"Unsupported GitHub query field: {name}.")

    roots = list(fields(op.selection_set))
    if (
        op.operation == OperationType.MUTATION
        and len(roots) == 1
        and roots[0].name.value == "createPullRequest"
    ):
        field = roots[0]
        if op.directives or field.directives or op.selection_set.selections != (field,):
            raise ValueError("Use an unconditional pull request creation operation.")
        value = arguments(field).get("input")
        if not isinstance(value, dict):
            raise ValueError("Missing pull request input.")
        return GraphRequest(
            (),
            TypeAdapter(dict[str, object]).validate_python(value),
            field.alias.value if field.alias else field.name.value,
        )
    if op.operation != OperationType.QUERY:
        raise ValueError("This GitHub mutation is not enabled.")
    repos: list[str] = []
    for root in roots:
        if root.selection_set is None:
            raise ValueError("Missing GitHub query selection.")
        if root.name.value in ("__type", "__schema"):
            # These roots expose only GraphQL schema and CLI feature metadata.
            continue
        if root.name.value == "viewer":
            check(root.selection_set, "viewer")
            continue
        if root.name.value != "repository":
            raise ValueError("Only registered repository queries are enabled.")
        args = arguments(root)
        owner, name = args.get("owner"), args.get("name")
        if not isinstance(owner, str) or not isinstance(name, str):
            raise ValueError("A GitHub repository must be specified.")
        repos.append(f"{owner}/{name}".lower())
        check(root.selection_set, "pull")
    return GraphRequest(tuple(dict.fromkeys(repos)))
