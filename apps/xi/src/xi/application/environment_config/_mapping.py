from ...domain.environment_config import EffectiveEnvironmentConfig
from ._dto import EffectiveEnvironmentConfigDTO, EnvironmentConfigPreviewResponse


def config_preview(
    text: str, resolution: EffectiveEnvironmentConfig
) -> EnvironmentConfigPreviewResponse:
    return EnvironmentConfigPreviewResponse(
        text=text,
        resolution=EffectiveEnvironmentConfigDTO.model_validate(
            resolution, from_attributes=True
        ),
    )
