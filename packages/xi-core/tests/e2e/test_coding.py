import os
import platform
from pathlib import Path
from uuid import uuid4

import pytest
from sefios import SessionScope
from xi_core.coding import CodingService
from xi_core.environment import open_environment
from xi_core.git import collect_diff, prepare_repository
from xi_core.shell import Shell

pytestmark = pytest.mark.coding_e2e

_TASK = (
    "Create a file named calculator.py in the repository root. "
    "Implement a function add(a: int, b: int) -> int that returns a + b. "
    "Use the Shell tool to write the file; do not merely print the source code. "
    "Then run a Python command to confirm add(2, 3) == 5. "
    "Use only the Python standard library. Report the result briefly."
)


def _require_virtualization() -> None:
    system, machine = platform.system(), platform.machine()
    if system == "Linux":
        if not os.access("/dev/kvm", os.R_OK | os.W_OK):
            pytest.fail(
                "Coding E2E needs readable/writable /dev/kvm on Linux",
                pytrace=False,
            )
    elif (system, machine) != ("Darwin", "arm64"):
        pytest.fail(
            "Coding E2E needs Linux/KVM or macOS Apple Silicon",
            pytrace=False,
        )


async def test_llm_creates_and_verifies_calculator(repo: Path) -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        pytest.fail("OPENAI_API_KEY is required for coding E2E", pytrace=False)
    _require_virtualization()

    model = os.environ.get("XI_E2E_MODEL", "gpt-4o-mini")
    original_index = (repo / ".git/index").read_bytes()
    original_tracked = (repo / "tracked.txt").read_bytes()
    assert not (repo / "calculator.py").exists()

    async with open_environment(image="python:3.11") as environment:
        repository, base_commit = await prepare_repository(environment, repo)
        workspace = repository.workspace
        assert (
            await environment.execute(
                ["sh", "-c", "test ! -e calculator.py"], cwd=workspace.path
            )
        ).exit_code == 0

        shell = Shell(environment, workspace, timeout=30.0)
        scope = SessionScope(model=model, max_steps=12)
        async with scope.session(session_id=f"xi-coding-e2e-{uuid4().hex}"):
            summary = await CodingService(shell).implement(_TASK)

        assert isinstance(summary, str) and summary.strip()
        generated = await environment.read(f"{workspace.path}/calculator.py")
        assert b"def add" in generated

        checked = await environment.execute(
            [
                "python3",
                "-B",
                "-c",
                "from calculator import add; assert add(2, 3) == 5",
            ],
            cwd=workspace.path,
        )
        assert checked.exit_code == 0, checked.stderr.decode("utf-8", errors="replace")

        patch = await collect_diff(environment, repository, base_commit=base_commit)
        assert b"diff --git a/calculator.py b/calculator.py" in patch
        assert b"new file mode" in patch

    assert not (repo / "calculator.py").exists()
    assert (repo / "tracked.txt").read_bytes() == original_tracked
    assert (repo / ".git/index").read_bytes() == original_index
