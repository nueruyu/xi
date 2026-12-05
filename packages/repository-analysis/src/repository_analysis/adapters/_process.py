import subprocess
from pathlib import Path

from ..architecture import CheckResult, Violation


def run_check(root: Path, command: list[str], rule: str) -> CheckResult:
    result = subprocess.run(
        command, cwd=root, capture_output=True, text=True, check=False
    )
    message = "\n".join(
        part.strip() for part in (result.stdout, result.stderr) if part.strip()
    )
    if result.returncode == 0:
        return CheckResult(())
    if result.returncode == 1:
        return CheckResult((Violation(rule, message or f"{rule} failed"),))
    return CheckResult((), (f"{rule}: {message or result.returncode}",))
