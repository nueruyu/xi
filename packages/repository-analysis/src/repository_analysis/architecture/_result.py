from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    rule_id: str
    message: str
    project_id: str | None = None
    path: str | None = None
    line: int | None = None


@dataclass(frozen=True)
class CheckResult:
    violations: tuple[Violation, ...]
    errors: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return not self.violations and not self.errors
