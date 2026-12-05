from pydantic import BaseModel, Field

from ...domain.environment_config import DEFAULT_IMAGE


class SaveEnvironmentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    image: str = Field(default=DEFAULT_IMAGE, min_length=1, max_length=300)
    repositories: list[str] = Field(min_length=1)
    environment_policy: str | None = None

    def policy_for(self, previous: str) -> str:
        return previous if self.environment_policy is None else self.environment_policy


class EnvironmentDTO(BaseModel):
    environment_policy: str

    id: str
    name: str
    image: str
    repositories: list[str]
    https_hosts: list[str]


class SaveEnvironmentResponse(BaseModel):
    environment: EnvironmentDTO


class ListEnvironmentsResponse(BaseModel):
    environments: list[EnvironmentDTO]
