import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    (path / "tracked.txt").write_text("original\n")
    for args in (["init"], ["add", "."], ["commit", "-m", "baseline"]):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=xi-test",
                "-c",
                "user.email=xi@test.invalid",
                "-c",
                "commit.gpgsign=false",
                "-C",
                str(path),
                *args,
            ],
            check=True,
            capture_output=True,
        )
    return path
