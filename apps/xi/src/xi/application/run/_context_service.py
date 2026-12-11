from abc import ABC, abstractmethod

from ...domain.run import ModelProfile, RunId
from ...domain.session import SessionId


class ContextService(ABC):
    @abstractmethod
    async def build(
        self,
        session_id: SessionId,
        run_id: RunId,
        *,
        instruction: str,
        model_profile: ModelProfile = ModelProfile.MEDIUM,
    ) -> str: ...
