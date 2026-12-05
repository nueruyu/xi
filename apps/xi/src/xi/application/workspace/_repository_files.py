from abc import ABC, abstractmethod

from ...domain.run import RunId


class RepositoryFiles(ABC):
    @abstractmethod
    async def list_files(
        self, run_id: RunId, repository: str, pattern: str, offset: int, limit: int
    ) -> str: ...

    @abstractmethod
    async def project_instructions(
        self, run_id: RunId, repository: str, directory: str
    ) -> str: ...

    @abstractmethod
    async def read_file(
        self,
        run_id: RunId,
        repository: str,
        path: str,
        start_line: int,
        line_count: int,
    ) -> str: ...

    @abstractmethod
    async def search_files(
        self,
        run_id: RunId,
        repository: str,
        query: str,
        path: str,
        regex: bool,
        max_matches: int,
    ) -> str: ...

    @abstractmethod
    async def apply_patch(self, run_id: RunId, repository: str, patch: str) -> str: ...
