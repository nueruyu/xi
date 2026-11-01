from pathlib import Path

from .contracts import ModelingProblem

CASE_ID = "incident_response_update_v5"


def load_problem() -> ModelingProblem:
    """Load the English problem and interpolate the candidate names."""
    template = Path(__file__).with_name("problem.md").read_text(encoding="utf-8")
    if template.count("{candidates}") != 1:
        raise ValueError("Expected exactly one candidate placeholder")
    candidates = Path(__file__).with_name("candidates.md").read_text(encoding="utf-8")
    return ModelingProblem(description=template.replace("{candidates}", candidates))


PROBLEM = load_problem()
