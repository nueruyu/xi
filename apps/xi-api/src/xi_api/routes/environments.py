from fastapi import APIRouter
from xi_core.application import environments

from .._composition import AppContainer


def environment_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/environments", tags=["environments"])

    @router.get("")
    async def list_environments() -> environments.ListEnvironmentsResponse:
        return await container.list_environments.execute()

    @router.post("", status_code=201)
    async def create_environment(
        request: environments.SaveEnvironmentRequest,
    ) -> environments.SaveEnvironmentResponse:
        return await container.save_environment.execute(request)

    @router.put("/{environment_id}")
    async def update_environment(
        environment_id: str,
        request: environments.SaveEnvironmentRequest,
    ) -> environments.SaveEnvironmentResponse:
        return await container.save_environment.execute(
            request, environment_id=environment_id
        )

    return router
