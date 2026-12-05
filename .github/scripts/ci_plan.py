"""Convert repository-analysis results into xi's CI job and test selection."""

import json
import sys
from pathlib import Path
from typing import Any


def select(impact: dict[str, Any]) -> dict[str, object]:
    projects = impact["projects"]
    full = impact["full"]
    python = [project for project in projects if "python" in project["ecosystems"]]
    npm = [project["id"] for project in projects if "npm" in project["ecosystems"]]
    ids = {project["id"] for project in projects}
    pytest_args = (
        ["--cov"]
        if full
        else [
            *(project["root"] + "/tests" for project in python),
            # The independent evaluations are inexpensive and share the Python environment.
            "evals",
            *("--cov=" + project["options"]["module"] for project in python),
        ]
    )
    return {
        "full": full,
        "python": bool(python) or full,
        "schema": bool(python) or "@xi/api-client" in ids or full,
        "web": bool(npm) or full,
        "e2e": "xi-web" in ids or full,
        "pytest_args": pytest_args,
        "npm_projects": npm,
    }


if __name__ == "__main__":
    impact = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print("selection=" + json.dumps(select(impact), separators=(",", ":")))
