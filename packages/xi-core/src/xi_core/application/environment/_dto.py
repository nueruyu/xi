from pydantic import AliasChoices, BaseModel, Field, computed_field

from ...domain.environment_policy import DEFAULT_IMAGE, repository_policy_text


class SaveEnvironmentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    image: str = Field(default=DEFAULT_IMAGE, min_length=1, max_length=300)
    repositories: list[str] = Field(min_length=1)
    environment_policy: str | None = Field(
        default=None,
        validation_alias=AliasChoices("environment_policy", "repository_policy"),
    )
    https_hosts: list[str] | None = Field(default=None, max_length=64)


class EnvironmentDTO(BaseModel):
    environment_policy: str

    @computed_field
    @property
    def repository_policy(self) -> str:
        return repository_policy_text(self.environment_policy)

    id: str
    name: str
    image: str
    repositories: list[str]
    https_hosts: list[str]


class SaveEnvironmentResponse(BaseModel):
    environment: EnvironmentDTO


class ListEnvironmentsResponse(BaseModel):
    environments: list[EnvironmentDTO]
