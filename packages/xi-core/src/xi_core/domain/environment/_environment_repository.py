from abc import ABC, abstractmethod

from ._environment import Environment
from ._values import EnvironmentId


class EnvironmentRepository(ABC):
    @abstractmethod
    async def get(self, environment_id: EnvironmentId) -> Environment | None: ...
    @abstractmethod
    async def list(self) -> list[Environment]: ...
    @abstractmethod
    async def save(self, environment: Environment) -> None: ...
