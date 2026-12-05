from pydantic import BaseModel

from ...domain.environment_config import ConfigSource, WebResearchMode
from ...domain.repository_access import Decision, RepositoryRule


class PreviewEnvironmentConfigRequest(BaseModel):
    text: str
    repositories: list[str]


class PreviewSessionConfigRequest(BaseModel):
    text: str


class NetworkPolicyDTO(BaseModel):
    inherit: bool
    add: tuple[str, ...]
    remove: tuple[str, ...]


class ResolvedHttpsHostDTO(BaseModel):
    host: str
    source: ConfigSource
    allowed: bool


class NetworkResolutionDTO(BaseModel):
    default_hosts: tuple[str, ...]
    environment: NetworkPolicyDTO
    session: NetworkPolicyDTO | None
    environment_hosts: tuple[str, ...]
    effective_hosts: tuple[str, ...]
    hosts: tuple[ResolvedHttpsHostDTO, ...]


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


class EffectiveEnvironmentConfigDTO(BaseModel):
    network: NetworkResolutionDTO
    web_research: WebResearchResolutionDTO
    repositories: tuple[RepositoryRuleResolutionDTO, ...]


class EnvironmentConfigPreviewResponse(BaseModel):
    text: str
    resolution: EffectiveEnvironmentConfigDTO


class SaveSessionPolicyRequest(BaseModel):
    session: str


class SessionPolicyDTO(SaveSessionPolicyRequest):
    environment: str
    inherited_https_hosts: tuple[str, ...]
