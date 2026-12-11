import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def legacy_database(tmp_path: Path) -> Path:
    schema = (
        Path(__file__).resolve().parents[3]
        / "packages/xi-db/tests/integration/fixtures/0001_xi_sqlite.sql"
    )
    path = tmp_path / "xi.sqlite3"
    with closing(sqlite3.connect(path)) as database:
        database.executescript(schema.read_text())
        database.executescript("""
            INSERT INTO environments(id,name,image,repositories)
                VALUES ('env','Env','python','["example/one","example/two"]');
            INSERT INTO sessions(id,environment_id,name,image,repositories,title,created_at)
                VALUES ('session','env','Env','python','["example/one","example/two"]','Test','2026-01-01T00:00:00Z');
        """)
    return path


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
