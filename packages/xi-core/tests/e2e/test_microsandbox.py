import asyncio
import os
import platform
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from microsandbox import ExecTimeoutError, Sandbox, SandboxNotFoundError
from xi_core import sandbox as module
from xi_core.sandbox import WorkspaceError, open_repository

pytestmark = pytest.mark.sandbox_e2e

_BROKEN = "def add(a, b):\n    return a - b\n"
_FIXED = "def add(a, b):\n    return a + b\n"


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        [
            "git",
            "--no-optional-locks",
            "-c",
            "user.name=xi-test",
            "-c",
            "user.email=xi@test.invalid",
            "-c",
            "commit.gpgsign=false",
            "-C",
            str(repo),
            *args,
        ],
        check=True,
        capture_output=True,
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    system, machine = platform.system(), platform.machine()
    if system == "Linux":
        if not os.access("/dev/kvm", os.R_OK | os.W_OK):
            pytest.fail(
                "Sandbox E2E requires accessible /dev/kvm on Linux. Run on a Linux/KVM host; ordinary pytest needs no virtualization."
            )
    elif (system, machine) != ("Darwin", "arm64"):
        pytest.fail(
            "Sandbox E2E supports Linux/KVM or macOS Apple Silicon; Windows preview is not verified by xi."
        )
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "calculator.py").write_text(_BROKEN)
    (repo / "obsolete.py").write_text("LEGACY = True\n")
    (repo / ".gitattributes").write_text(
        "tests/ export-ignore\nmetadata.txt export-subst\n"
    )
    (repo / "metadata.txt").write_text("$Format:%H$\n")
    (repo / "calculator-link").symlink_to("calculator.py")
    (repo / "check.sh").write_text("#!/bin/sh\nexit 0\n")
    (repo / "check.sh").chmod(0o755)
    (repo / ".gitignore").write_text("__pycache__/\n*.pyc\nobsolete.py\n")
    (repo / "tests/test_calculator.py").write_text(
        "import unittest\nfrom calculator import add\n\n"
        "class CalculatorTest(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"
    )
    git(repo, "init")
    git(repo, "add", ".")
    git(repo, "add", "--force", "obsolete.py")
    git(repo, "commit", "-m", "baseline")
    return repo


def assert_host_unchanged(repo: Path, index: bytes, head: bytes) -> None:
    assert (repo / "calculator.py").read_text() == _BROKEN
    assert (repo / "obsolete.py").read_text() == "LEGACY = True\n"
    assert not (repo / "new.py").exists()
    assert (repo / ".git/index").read_bytes() == index
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == b""
    assert git(repo, "rev-parse", "HEAD") == head


async def test_vm_edit_test_diff_and_isolation(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = uuid4()
    monkeypatch.setattr(module, "uuid4", lambda: token)
    index = (repo / ".git/index").read_bytes()
    head = git(repo, "rev-parse", "HEAD")
    async with open_repository(repo) as workspace:
        assert await workspace.read_text("calculator.py") == _BROKEN
        assert await workspace.read_text("metadata.txt") == "$Format:%H$\n"
        metadata = await workspace.run(
            [
                "python3",
                "-c",
                "import os, stat; assert os.readlink('calculator-link') == 'calculator.py'; "
                "assert stat.S_IMODE(os.stat('check.sh').st_mode) == 0o755; "
                "assert os.path.isfile('tests/test_calculator.py')",
            ]
        )
        assert metadata.exit_code == 0, metadata.stderr
        tools = await workspace.run(
            [
                "sh",
                "-c",
                "command -v python3 && command -v git && command -v tar && command -v sh",
            ]
        )
        assert tools.exit_code == 0, tools.stderr
        command = ["python3", "-B", "-m", "unittest", "discover", "-s", "tests", "-v"]
        broken = await workspace.run(command)
        assert broken.exit_code != 0
        assert "FAIL: test_add" in broken.stderr
        await workspace.write_text("calculator.py", _FIXED)
        fixed = await workspace.run(command)
        assert fixed.exit_code == 0, fixed.stderr
        assert "Ran 1 test" in fixed.stderr
        await workspace.write_text("new.py", "NEW = True\n")
        assert (await workspace.run(["rm", "obsolete.py"])).exit_code == 0
        patch = await workspace.diff()
        assert "diff --git a/calculator.py b/calculator.py" in patch
        assert "new file mode" in patch and "b/new.py" in patch
        assert "deleted file mode" in patch and "a/obsolete.py" in patch
        assert "+    return a + b" in patch
        assert_host_unchanged(repo, index, head)
        with pytest.raises(WorkspaceError, match="command output exceeds 1 MiB"):
            await workspace.run(
                [
                    "python3",
                    "-c",
                    "import sys; sys.stdout.write('x' * (2 * 1024 * 1024))",
                ]
            )
        assert (
            await workspace.run(["python3", "-c", "print('still alive')"])
        ).stdout.strip() == "still alive"
        created = await workspace.run(
            [
                "python3",
                "-c",
                "from pathlib import Path; Path('large.txt').write_bytes(b'x' * (1024 * 1024 + 1))",
            ]
        )
        assert created.exit_code == 0
        with pytest.raises(WorkspaceError, match="file read exceeds 1 MiB"):
            await workspace.read_text("large.txt")
        assert await workspace.read_text("calculator.py") == _FIXED
        network = await workspace.run(
            [
                "python3",
                "-c",
                "import socket\n"
                "try:\n    s = socket.create_connection(('1.1.1.1', 443), timeout=2)\n"
                "except OSError:\n    print('connection denied')\n"
                "else:\n    s.close()\n    raise SystemExit('unexpected network access')\n",
            ],
            timeout=5,
        )
        assert network.exit_code == 0 and "connection denied" in network.stdout
        secrets = await workspace.run(
            [
                "python3",
                "-c",
                "import os; assert not any(k in os.environ for k in "
                "('OPENAI_API_KEY', 'GH_TOKEN', 'GITHUB_TOKEN', 'SSH_AUTH_SOCK'))",
            ]
        )
        assert secrets.exit_code == 0
        with pytest.raises(ExecTimeoutError):
            await asyncio.wait_for(
                workspace.run(
                    ["python3", "-c", "import time; time.sleep(30)"], timeout=0.2
                ),
                timeout=10,
            )
    assert_host_unchanged(repo, index, head)
    with pytest.raises(SandboxNotFoundError):
        await Sandbox.get(f"xi-{token.hex}")


async def test_vm_cleanup_after_body_exception(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = uuid4()
    monkeypatch.setattr(module, "uuid4", lambda: token)
    index = (repo / ".git/index").read_bytes()
    head = git(repo, "rev-parse", "HEAD")
    with pytest.raises(RuntimeError, match="deliberate body failure"):
        async with open_repository(repo):
            raise RuntimeError("deliberate body failure")
    with pytest.raises(SandboxNotFoundError):
        await Sandbox.get(f"xi-{token.hex}")
    assert_host_unchanged(repo, index, head)
