from pathlib import Path
from typing import get_args

from .contracts import ConceptName, ModelingProblem

CASE_ID = "incident_response_update_v3"


def load_problem() -> ModelingProblem:
    """Load the English problem and interpolate the candidate names."""
    template = Path(__file__).with_name("problem.md").read_text(encoding="utf-8")
    if template.count("{candidates}") != 1:
        raise ValueError("Expected exactly one candidate placeholder")
    candidates = "\n".join(f"- `{name}`" for name in get_args(ConceptName))
    return ModelingProblem(description=template.replace("{candidates}", candidates))


PROBLEM = load_problem()
