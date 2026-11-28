from collections.abc import Collection
from typing import Literal

from toml_policy import Decision as Decision
from toml_policy import Policy, PolicySchema, resolve

RepositoryOperation = Literal["read", "push", "pull_request"]

_schema = PolicySchema(
    "repositories",
    ("read", "push.session_branch", "push.other_branches", "create_pull_request"),
)


class RepositoryPolicy:
    @staticmethod
    def parse(text: str, repositories: Collection[str]) -> Policy:
        return _schema.parse(text, scopes=repositories)

    @classmethod
    def resolve(
        cls,
        repository: str,
        action: RepositoryOperation,
        *,
        session_branch: bool,
        repositories: Collection[str],
        policies: tuple[str, ...],
    ) -> Decision | None:
        if repository not in repositories:
            return "deny"
        if action == "push":
            operation = (
                "push.session_branch" if session_branch else "push.other_branches"
            )
        else:
            operation = "create_pull_request" if action == "pull_request" else "read"
        configured = resolve(
            (cls.parse(text, repositories) for text in policies), repository, operation
        )
        if configured is not None:
            return configured
        if action == "read":
            return "allow"
        if action == "push" and not session_branch:
            return "deny"
        # Default interactive confirmation permits a session grant.
        return None
