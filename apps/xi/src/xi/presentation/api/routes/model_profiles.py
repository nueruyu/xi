from fastapi import APIRouter
from pydantic import BaseModel

from ....composition import Settings
from ....domain.run import ModelProfile


class CodingModelProfileDTO(BaseModel):
    profile: ModelProfile
    model: str
    reasoning_effort: str | None


def model_profile_routes(settings: Settings) -> APIRouter:
    router = APIRouter(tags=["runs"])

    @router.get("/model-profiles")
    async def list_model_profiles() -> list[CodingModelProfileDTO]:
        profiles: list[CodingModelProfileDTO] = []
        for profile in ModelProfile:
            config = settings.coding_model_config(profile)
            profiles.append(
                CodingModelProfileDTO(
                    profile=profile,
                    model=config.model,
                    reasoning_effort=config.reasoning_effort,
                )
            )
        return profiles

    return router
