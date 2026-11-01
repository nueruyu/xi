from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConceptSelectionSkill:
    """Reusable guidance for selecting business concepts across use cases."""

    guidance: str
