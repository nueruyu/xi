import tomllib
from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Decision = Literal["allow", "ask", "deny"]
Operation = Literal["read", "push", "pull_request"]


def session_branch_name(session_id: str) -> str:
    return f"xi/session-{session_id}"


class _Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Push(_Settings):
    session_branch: Decision | None = None
    other_branches: Decision | None = None


class _Repository(_Settings):
    read: Decision | None = None
    push: _Push = Field(default_factory=_Push)
    create_pull_request: Decision | None = None


class RepositoryPolicy(_Settings):
    repositories: dict[str, _Repository] = Field(default_factory=dict)

    @classmethod
    def parse(cls, text: str, repositories: Collection[str]) -> "RepositoryPolicy":
        try:
            policy = cls.model_validate(tomllib.loads(text))
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Invalid repository policy TOML: {exc}") from exc
        except ValidationError as exc:
            error = exc.errors()[0]
            key = ".".join(map(str, error["loc"]))
            raise ValueError(f"{key}: {error['msg']}") from exc
        for slug in policy.repositories:
            if slug not in repositories:
                raise ValueError(f"repositories.{slug}: repository is not registered.")
        return policy

    def decision(
        self, repository: str, action: Operation, *, session_branch: bool
    ) -> Decision | None:
        rule = self.repositories.get(repository)
        if rule is None:
            return None
        if action == "read":
            return rule.read
        if action == "pull_request":
            return rule.create_pull_request
        return rule.push.session_branch if session_branch else rule.push.other_branches

    @classmethod
    def resolve(
        cls,
        repository: str,
        action: Operation,
        branch: str,
        *,
        session_id: str,
        repositories: Collection[str],
        policies: tuple[str, ...],
    ) -> Decision | None:
        if repository not in repositories:
            return "deny"
        own = branch == session_branch_name(session_id)
        for text in policies:
            rule = cls.parse(text, repositories).decision(
                repository, action, session_branch=own
            )
            if rule is not None:
                return rule
        if action == "read":
            return "allow"
        if action == "push" and not own:
            return "deny"
        return None
