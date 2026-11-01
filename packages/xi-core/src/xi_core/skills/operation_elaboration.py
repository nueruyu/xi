from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class OperationElaborationSkill:
    """Reusable guidance for deriving operations and their information needs."""

    guidance: str
