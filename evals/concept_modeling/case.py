import json
from pathlib import Path

from .contracts import ModelingProblem, OperationAnalysis

CASE_ID = "incident_response_update_v6"


def load_problem() -> ModelingProblem:
    """Load the English problem and interpolate the candidate names."""
    template = Path(__file__).with_name("problem.md").read_text(encoding="utf-8")
    if template.count("{candidates}") != 1:
        raise ValueError("Expected exactly one candidate placeholder")
    candidates = Path(__file__).with_name("candidates.md").read_text(encoding="utf-8")
    return ModelingProblem(description=template.replace("{candidates}", candidates))


PROBLEM = load_problem()


def load_operations_problem() -> ModelingProblem:
    """Use the same application scope and use cases, without candidate names."""
    scope, marker, _ = PROBLEM.description.partition("## Modeling task")
    if not marker:
        raise ValueError("Missing modeling task heading")
    guidance = Path(__file__).with_name("operations.md").read_text(encoding="utf-8")
    return ModelingProblem(description=f"{scope.rstrip()}\n\n{guidance.strip()}")


def with_operations(analysis: OperationAnalysis) -> ModelingProblem:
    """Provide the breakdown as non-authoritative input to concept selection."""
    heading = "## Modeling task"
    if PROBLEM.description.count(heading) != 1:
        raise ValueError("Expected exactly one modeling task heading")
    details = json.dumps(analysis.model_dump(mode="json"), indent=2, ensure_ascii=False)
    expansion = (
        "## Model-generated use-case operations\n\n"
        "The following breakdown is an interpretation of the use cases, not "
        "additional requirements. Follow the original application scope and "
        "use cases if any detail conflicts.\n\n"
        f"```json\n{details}\n```\n\n"
    )
    return ModelingProblem(
        description=PROBLEM.description.replace(heading, expansion + heading, 1)
    )


OPERATIONS_PROBLEM = load_operations_problem()
