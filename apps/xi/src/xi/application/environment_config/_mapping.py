from ...domain.environment_config import EnvironmentConfigResolution
from ...domain.session import Session
from ._dto import (
    EnvironmentConfigPreviewResponse,
    EnvironmentConfigResolutionDTO,
    SessionPolicyDTO,
)


def session_config_dto(session: Session) -> SessionPolicyDTO:
    return SessionPolicyDTO(
        environment=session.environment.policy,
        inherited_https_hosts=session.environment.https_hosts,
        session=session.policy,
    )


def config_preview(
    text: str, resolution: EnvironmentConfigResolution
) -> EnvironmentConfigPreviewResponse:
    return EnvironmentConfigPreviewResponse(
        text=text,
        resolution=EnvironmentConfigResolutionDTO.model_validate(
            resolution, from_attributes=True
        ),
    )
