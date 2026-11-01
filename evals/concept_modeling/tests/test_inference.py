import inspect
from dataclasses import asdict
from importlib.resources import files

from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector
from xi_core.skills.concept_selection import ConceptSelectionSkill
from xi_core.skills.operation_elaboration import OperationElaborationSkill

from evals.concept_modeling.case import OPERATIONS_PROBLEM, PROBLEM, with_operations
from evals.concept_modeling.contracts import (
    Operation,
    OperationAnalysis,
    UseCaseOperations,
)
from evals.concept_modeling.inference import ConceptModelingService
from evals.concept_modeling.run import read_operation_skill, read_skill


def test_concept_modeling_has_no_tools() -> None:
    registry = DefaultToolCollector().collect(
        [Capability(ConceptModelingService(), None)]
    )
    assert registry.get_all() == []


def test_skill_is_typed_and_independent_of_the_problem_vocabulary() -> None:
    skill = read_skill()
    assert isinstance(skill, ConceptSelectionSkill)
    assert asdict(skill) == {"guidance": skill.guidance}
    assert skill.guidance == (
        files("xi_core.skills")
        .joinpath("concept_selection.md")
        .read_text(encoding="utf-8")
    )
    assert skill.guidance.startswith("# Concept Selection")
    assert [line for line in skill.guidance.splitlines() if line.startswith("## ")] == [
        "## 1. Extract concepts",
        "## 2. Select concepts",
        "## 3. Determine how to handle each concept",
        "## 4. Verify sufficiency",
    ]
    assert all(
        term not in skill.guidance
        for term in (
            "Update-Oriented",
            "Domain",
            "business",
            "container",
            "managed_entity",
            "entity_reference",
            "entity_snapshot",
            "incident",
            "restoration_record",
        )
    )


def test_inference_method_has_task_and_skill_docstring() -> None:
    instructions = inspect.getdoc(ConceptModelingService.model)
    assert instructions is not None
    assert "problem's candidate names and classification definitions" in instructions
    assert "skill's general selection guidance" in instructions


def test_operation_analysis_is_separate_from_candidate_selection() -> None:
    scope = PROBLEM.description.split("## Modeling task", 1)[0]
    assert OPERATIONS_PROBLEM.description.startswith(scope)
    assert "## Change use cases" in OPERATIONS_PROBLEM.description
    assert "## Modeling task" not in OPERATIONS_PROBLEM.description
    assert "### Candidate meanings" not in OPERATIONS_PROBLEM.description
    assert "managed_entity" not in OPERATIONS_PROBLEM.description
    assert "entity_snapshot" not in OPERATIONS_PROBLEM.description
    assert "Return each operation's description" in OPERATIONS_PROBLEM.description
    assert "the information it reads" in OPERATIONS_PROBLEM.description
    assert "Do not select or classify concepts" in OPERATIONS_PROBLEM.description


def test_operation_analysis_is_embedded_without_changing_original_task() -> None:
    analysis = OperationAnalysis(
        use_cases=[
            UseCaseOperations(
                name="Associate a later report",
                operations=[
                    Operation(
                        description="Compare the report with the ongoing response.",
                        reads=[
                            "Affected system of the report",
                            "Observed condition of the report",
                            "Observation time of the report",
                        ],
                        changes=[],
                    ),
                    Operation(
                        description="Associate the matching report.",
                        reads=["Identity of the report"],
                        changes=["Association of the report with the response"],
                    ),
                ],
            )
        ]
    )
    expanded = with_operations(analysis)
    assert PROBLEM.description not in (
        OPERATIONS_PROBLEM.description,
        expanded.description,
    )
    assert expanded.description.startswith(
        PROBLEM.description.split("## Modeling task", 1)[0]
    )
    assert (
        expanded.description.split("## Modeling task", 1)[1]
        == (PROBLEM.description.split("## Modeling task", 1)[1])
    )
    assert '"name": "Associate a later report"' in expanded.description
    assert '"reads": [' in expanded.description
    assert '"changes": [' in expanded.description
    assert "Affected system of the report" in expanded.description
    assert "Association of the report with the response" in expanded.description
    assert "not additional requirements" in expanded.description
    assert "follow the original" in expanded.description.lower()
    assert PROBLEM.description.count("### Candidate meanings") == 1
    assert expanded.description.count("### Candidate meanings") == 1


def test_operation_analysis_has_structured_schema() -> None:
    output = OperationAnalysis.model_json_schema()
    assert "use_cases" in output["required"]
    assert "UseCaseOperations" in output["$defs"]
    entry = output["$defs"]["UseCaseOperations"]
    assert set(entry["required"]) == {"name", "operations"}
    assert entry["properties"]["operations"]["items"]["$ref"] == "#/$defs/Operation"
    operation = output["$defs"]["Operation"]
    assert set(operation["required"]) == {"description", "reads", "changes"}
    assert operation["properties"]["reads"]["items"]["type"] == "string"
    assert operation["properties"]["changes"]["items"]["type"] == "string"


def test_elaboration_method_has_distinct_instructions() -> None:
    instructions = inspect.getdoc(ConceptModelingService.elaborate)
    assert instructions is not None
    assert "concrete operations and information" in instructions
    assert "skill's extraction guidance" in instructions
    assert "not concepts or implementation design" in instructions


def test_operation_skill_is_typed_packaged_and_generic() -> None:
    skill = read_operation_skill()
    assert isinstance(skill, OperationElaborationSkill)
    assert asdict(skill) == {"guidance": skill.guidance}
    assert skill.guidance == (
        files("xi_core.skills")
        .joinpath("operation_elaboration.md")
        .read_text(encoding="utf-8")
    )
    assert skill.guidance.startswith("# Operation Elaboration")
    assert [line for line in skill.guidance.splitlines() if line.startswith("## ")] == [
        "## 1. Identify operations",
        "## 2. Identify required information",
        "## 3. Respect the processing boundary",
        "## 4. Verify completeness",
    ]
    assert "What existing information must be read or compared" in skill.guidance
    assert "What information or state must be created" in skill.guidance
    assert 'vague descriptions such as "data", "details", or "contents"' in (
        skill.guidance
    )
    assert all(
        word not in skill.guidance.lower()
        for word in ("incident", "alert", "assignee", "restoration_record")
    )
