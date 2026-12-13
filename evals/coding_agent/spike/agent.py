"""Deterministic infrastructure probe, deliberately not a coding agent."""

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from .environment import MicrosandboxEnvironment


class WorkspaceProbeAgent(BaseAgent):
    @staticmethod
    def name() -> str:
        return "xi-workspace-probe"

    def version(self) -> str:
        return "1"

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        if not isinstance(environment, MicrosandboxEnvironment):
            raise TypeError("The workspace probe requires its Microsandbox environment.")
        result = await environment.exec(
            "set -eu; "
            'test "$(pwd)" = /app; '
            "test ! -e /tests/test.sh; "
            "test ! -e /solution/solve.sh; "
            "test ! -e output.txt; "
            "tr '[:lower:]' '[:upper:]' < input.txt > output.txt; "
            "cat /proc/sys/kernel/random/boot_id > .probe-boot-id"
        )
        if result.return_code != 0:
            raise RuntimeError(f"Probe preconditions or write failed: {result.stderr}")
        await environment.restart()
