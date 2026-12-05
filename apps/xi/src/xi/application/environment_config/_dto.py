from typing import Literal

from pydantic import BaseModel, Field
from xi_config import TomlEdit, TomlValue, edit_toml

from ...domain.environment_config import ConfigSource, WebResearchMode
from ...domain.repository_access import Decision, RepositoryRule


class TomlEditDTO(BaseModel):
    op: Literal["set", "remove"]
    path: tuple[str, ...]
    value: TomlValue | None = None


class PreviewSessionConfigRequest(BaseModel):
    text: str
    edits: list[TomlEditDTO] = Field(default_factory=list[TomlEditDTO])

    def edited_text(self) -> str:
        return edit_toml(
            self.text,
            [TomlEdit(edit.op, edit.path, edit.value) for edit in self.edits],
        )


class PreviewEnvironmentConfigRequest(PreviewSessionConfigRequest):
    repositories: list[str]


class NetworkPolicyDTO(BaseModel):
    inherit: bool
    add: tuple[str, ...]
    remove: tuple[str, ...]


class HttpsHostAccessDTO(BaseModel):
    host: str
    source: ConfigSource
    allowed: bool


class NetworkResolutionDTO(BaseModel):
    default_hosts: tuple[str, ...]
    environment: NetworkPolicyDTO
    session: NetworkPolicyDTO | None
    environment_hosts: tuple[str, ...]
    effective_hosts: tuple[str, ...]
    hosts: tuple[HttpsHostAccessDTO, ...]


class WebResearchPolicyDTO(BaseModel):
    mode: WebResearchMode
    allowed_hosts: tuple[str, ...]


class WebResearchResolutionDTO(BaseModel):
    default: WebResearchPolicyDTO
    environment: WebResearchPolicyDTO | None
    session: WebResearchPolicyDTO | None
    effective: WebResearchPolicyDTO
    source: ConfigSource


class RepositoryRuleResolutionDTO(BaseModel):
    repository: str
    operation: RepositoryRule
    default: Decision
    environment: Decision | None
    session: Decision | None
    effective: Decision
    can_grant: bool
    source: ConfigSource


class EnvironmentConfigResolutionDTO(BaseModel):
    network: NetworkResolutionDTO
    web_research: WebResearchResolutionDTO
    repositories: tuple[RepositoryRuleResolutionDTO, ...]


class EnvironmentConfigPreviewResponse(BaseModel):
    text: str
    resolution: EnvironmentConfigResolutionDTO


class SaveSessionPolicyRequest(BaseModel):
    session: str


class SessionPolicyDTO(SaveSessionPolicyRequest):
    environment: str
    inherited_https_hosts: tuple[str, ...]
