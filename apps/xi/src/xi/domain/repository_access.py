from collections.abc import Collection
from dataclasses import dataclass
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
    "push.managed",
    "push.create",
    "push.other",
    "create_pull_request",
    "pull_request.write.managed",
    "pull_request.write.other",
    "pull_request.merge",
    "issue.write",
    "comment.write",
]
_DEFAULT_DECISIONS: dict[RepositoryRule, Decision | None] = {
    "read": "allow",
    "push.managed": None,
    "push.create": "ask",
    "push.other": "deny",
    "create_pull_request": None,
    "pull_request.write.managed": None,
    "pull_request.write.other": "deny",
    "pull_request.merge": "deny",
    "issue.write": None,
    "comment.write": None,
}
REPOSITORY_RULES = tuple(_DEFAULT_DECISIONS)
_DIRECT_RULES: dict[RepositoryOperation, RepositoryRule] = {
    "read": "read",
    "pull_request": "create_pull_request",
    "pull_request_merge": "pull_request.merge",
    "issue_write": "issue.write",
    "comment_write": "comment.write",
}

repository_schema = PolicySchema("repositories", REPOSITORY_RULES)


@dataclass(frozen=True, slots=True)
class RepositoryPermission:
    decision: Decision | None
    configured: bool

    @property
    def may_promote(self) -> bool:
        return self.decision == "deny" and not self.configured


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
        return cls.resolve_rule_permission(repository, operation, policies).decision

    @classmethod
    def resolve_rule_permission(
        cls, repository: str, operation: RepositoryRule, policies: tuple[Policy, ...]
    ) -> RepositoryPermission:
        configured = resolve(policies, repository, operation)
        if configured is not None:
            return RepositoryPermission(configured, True)
        return RepositoryPermission(cls.default_decision(operation), False)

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
        return cls.resolve_permission(
            repository,
            action,
            managed=managed,
            repositories=repositories,
            policies=policies,
        ).decision

    @classmethod
    def resolve_permission(
        cls,
        repository: str,
        action: RepositoryOperation,
        *,
        managed: bool,
        repositories: Collection[str],
        policies: tuple[Policy, ...],
        creating_branch: bool = False,
    ) -> RepositoryPermission:
        if repository not in repositories:
            return RepositoryPermission("deny", True)
        operation: RepositoryRule
        if action == "push":
            operation = (
                "push.create"
                if creating_branch and not managed
                else "push.managed"
                if managed
                else "push.other"
            )
        elif action == "pull_request_update":
            operation = (
                "pull_request.write.managed" if managed else "pull_request.write.other"
            )
        else:
            operation = _DIRECT_RULES[action]
        return cls.resolve_rule_permission(repository, operation, policies)
