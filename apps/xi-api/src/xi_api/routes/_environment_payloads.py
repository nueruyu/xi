"""HTTP compatibility for clients that edit the repository rules and hosts separately."""

from pydantic import AliasChoices, BaseModel, Field, computed_field
from xi_core.application.environment import EnvironmentDTO, SaveEnvironmentRequest
from xi_core.infrastructure.legacy_environment_policy import (
    legacy_environment_policy,
    repository_policy_text,
)


class EnvironmentWrite(SaveEnvironmentRequest):
    environment_policy: str | None = Field(
        default=None,
        validation_alias=AliasChoices("environment_policy", "repository_policy"),
    )
    https_hosts: list[str] | None = Field(default=None, max_length=64)

    def policy_for(self, previous: str) -> str:
        if self.https_hosts is None:
            return super().policy_for(previous)
        repositories = (
            self.environment_policy
            if self.environment_policy is not None
            else repository_policy_text(previous)
        )
        return legacy_environment_policy(repositories, self.https_hosts)


class EnvironmentPayload(EnvironmentDTO):
    @computed_field
    @property
    def repository_policy(self) -> str:
        return repository_policy_text(self.environment_policy)


class EnvironmentResult(BaseModel):
    environment: EnvironmentPayload


class EnvironmentList(BaseModel):
    environments: list[EnvironmentPayload]
