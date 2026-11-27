from pydantic import BaseModel, Field


class SaveEnvironmentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    image: str = Field(default="python:3.11", min_length=1, max_length=300)
    repositories: list[str] = Field(min_length=1)


class EnvironmentDTO(BaseModel):
    id: str
    name: str
    image: str
    repositories: list[str]


class SaveEnvironmentResponse(BaseModel):
    environment: EnvironmentDTO


class ListEnvironmentsResponse(BaseModel):
    environments: list[EnvironmentDTO]
