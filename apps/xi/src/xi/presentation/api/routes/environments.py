from fastapi import APIRouter

from ....application import environment, environment_config
from ....composition import AppContainer
from ._environment_payloads import EnvironmentList, EnvironmentResult, EnvironmentWrite


def environment_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/environments", tags=["environments"])

    @router.get("", response_model=EnvironmentList)
    async def list_environments() -> environment.ListEnvironmentsResponse:
        return await container.list_environments.execute()

    @router.post("", status_code=201, response_model=EnvironmentResult)
    async def create_environment(
        request: EnvironmentWrite,
    ) -> environment.SaveEnvironmentResponse:
        return await container.save_environment.execute(request)

    @router.put("/{environment_id}", response_model=EnvironmentResult)
    async def update_environment(
        environment_id: str,
        request: EnvironmentWrite,
    ) -> environment.SaveEnvironmentResponse:
        return await container.save_environment.execute(
            request, environment_id=environment_id
        )

    @router.post("/config/preview")
    async def preview_environment_config(
        request: environment_config.PreviewEnvironmentConfigRequest,
    ) -> environment_config.EnvironmentConfigPreviewResponse:
        return await container.preview_environment_config.execute(request)

    return router
