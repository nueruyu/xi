from abc import ABC, abstractmethod

from ._environment import Environment


class EnvironmentRepository(ABC):
    @abstractmethod
    async def get(self, environment_id: str) -> Environment | None: ...
    @abstractmethod
    async def list(self) -> list[Environment]: ...
    @abstractmethod
    async def save(self, environment: Environment) -> None: ...
