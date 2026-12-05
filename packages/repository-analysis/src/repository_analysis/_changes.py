import subprocess
from pathlib import Path, PurePosixPath


def changed_paths(root: Path, base: str, head: str) -> tuple[PurePosixPath, ...]:
    # Disable rename detection so both the deleted and added paths are included.
    refs = [
        subprocess.run(
            ["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        for ref in (base, head)
    ]
    result = subprocess.run(
        [
            "git",
            "diff",
            "--no-renames",
            "--name-only",
            "-z",
            f"{refs[0]}...{refs[1]}",
            "--",
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return tuple(
        PurePosixPath(path.decode("utf-8"))
        for path in result.stdout.split(b"\0")
        if path
    )
