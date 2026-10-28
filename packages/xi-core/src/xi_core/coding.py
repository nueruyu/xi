from sefios import Tools, domain

from .shell import Shell

infer = domain("xi.coding").infer


class CodingService:
    _shell: Tools[Shell]

    def __init__(self, shell: Shell) -> None:
        self._shell = shell

    @infer
    async def implement(self, task: str) -> str:
        """Complete the coding task in the provided repository workspace.

        Use the Shell tool to inspect files, create or modify code, and run checks.
        Make the requested changes in the workspace, not in the final response.
        Verify the result with an executable command before reporting completion.
        Return a brief, factual summary of the work performed.
        """
        ...
