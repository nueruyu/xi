from collections.abc import Collection
from typing import Literal

from xi_config import Decision as Decision
from xi_config import Policy, PolicySchema, resolve

RepositoryOperation = Literal[
    "read",
    "push",
    "pull_request",
    "pull_request_update",
    "pull_request_merge",
    "issue_write",
    "comment_write",
]
RepositoryRule = Literal[
    "read",
    "push.session_branch",
    "push.other_branches",
    "create_pull_request",
    "pull_request.write.managed",
    "pull_request.write.other",
    "pull_request.merge",
    "issue.write",
    "comment.write",
]
# Existing TOML keys retain compatibility but refer to managed branch scopes.
_DEFAULT_DECISIONS: dict[RepositoryRule, Decision | None] = {
    "read": "allow",
    "push.session_branch": None,
    "push.other_branches": "deny",
    "create_pull_request": None,
    "pull_request.write.managed": None,
    "pull_request.write.other": "deny",
    "pull_request.merge": "deny",
    "issue.write": None,
    "comment.write": None,
}
REPOSITORY_RULES = tuple(_DEFAULT_DECISIONS)

repository_schema = PolicySchema("repositories", REPOSITORY_RULES)


class RepositoryPolicy:
    @staticmethod
    def parse(text: str, repositories: Collection[str]) -> Policy:
        return repository_schema.parse(text, scopes=repositories)

    @staticmethod
    def default_decision(operation: RepositoryRule) -> Decision | None:
        # The default interactive confirmation permits a session grant.
        return _DEFAULT_DECISIONS[operation]

    @classmethod
    def resolve_rule(
        cls, repository: str, operation: RepositoryRule, policies: tuple[Policy, ...]
    ) -> Decision | None:
        configured = resolve(policies, repository, operation)
        if configured is not None:
            return configured
        return cls.default_decision(operation)

    @classmethod
    def resolve(
        cls,
        repository: str,
        action: RepositoryOperation,
        *,
        managed: bool,
        repositories: Collection[str],
        policies: tuple[Policy, ...],
    ) -> Decision | None:
        if repository not in repositories:
            return "deny"
        operation: RepositoryRule
        if action == "push":
            operation = (
                "push.session_branch" if managed else "push.other_branches"
            )
        elif action == "pull_request_update":
            operation = (
                "pull_request.write.managed" if managed else "pull_request.write.other"
            )
        else:
            operation = {
                "read": "read",
                "pull_request": "create_pull_request",
                "pull_request_merge": "pull_request.merge",
                "issue_write": "issue.write",
                "comment_write": "comment.write",
            }[action]
        return cls.resolve_rule(repository, operation, policies)
