from collections.abc import Collection
from typing import Literal

from xi_config import Decision as Decision
from xi_config import Policy, PolicySchema, resolve

RepositoryOperation = Literal["read", "push", "pull_request"]
RepositoryRule = Literal[
    "read", "push.session_branch", "push.other_branches", "create_pull_request"
]
# Existing TOML keys retain compatibility but refer to managed branch scopes.
_DEFAULT_DECISIONS: dict[RepositoryRule, Decision | None] = {
    "read": "allow",
    "push.session_branch": None,
    "push.other_branches": "deny",
    "create_pull_request": None,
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
        else:
            operation = "create_pull_request" if action == "pull_request" else "read"
        return cls.resolve_rule(repository, operation, policies)
