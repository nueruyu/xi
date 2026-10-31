from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConceptBoundarySkill:
    identification: tuple[str, ...]
    responsibility: tuple[str, ...]
    verification: tuple[str, ...]


SKILL_V0 = ConceptBoundarySkill(
    identification=(
        "Identify concepts by their meaning and identity, not by similar names.",
    ),
    responsibility=(
        "Assign each attribute and behavior to the concept whose facts and state it describes.",
    ),
    verification=(
        "Distinguish references from lifecycle ownership; reject redundant or unsupported concepts and check consistency.",
    ),
)
