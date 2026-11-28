from pydantic import BaseModel, Field


class SaveEnvironmentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    image: str = Field(default="python:3.11", min_length=1, max_length=300)
    repositories: list[str] = Field(min_length=1)
    repository_policy: str | None = None
    https_hosts: list[str] = Field(default_factory=list, max_length=64)


class EnvironmentDTO(BaseModel):
    repository_policy: str = ""
    id: str
    name: str
    image: str
    repositories: list[str]
    https_hosts: list[str]


class SaveEnvironmentResponse(BaseModel):
    environment: EnvironmentDTO


class ListEnvironmentsResponse(BaseModel):
    environments: list[EnvironmentDTO]
