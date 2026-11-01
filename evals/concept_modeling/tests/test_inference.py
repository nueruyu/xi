import inspect
from dataclasses import asdict
from importlib.resources import files

from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling.inference import ConceptModelingService
from evals.concept_modeling.run import read_skill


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


def test_skill_v4_maps_information_and_checks_complete_coverage() -> None:
    skill = read_skill().guidance
    extraction = skill.split("## 1. Extract concepts", 1)[1].split(
        "## 2. Select concepts", 1
    )[0]
    verification = skill.split("## 4. Verify sufficiency", 1)[1]

    assert "For each required operation" in extraction
    assert "whose information must be read, compared, or associated" in extraction
    assert "subjects whose state must be changed" in extraction
    assert "what each required piece of information describes" in extraction
    assert "even when the requirements and candidate names use different terms" in (
        extraction
    )
    assert "merely because it is externally managed" in extraction
    assert "For every required read, comparison, decision, association" in (
        verification
    )
    assert "Remove concepts that add no distinct meaning" in verification


def test_inference_method_has_task_and_skill_docstring() -> None:
    instructions = inspect.getdoc(ConceptModelingService.model)
    assert instructions is not None
    assert "problem's candidate names and classification definitions" in instructions
    assert "skill's general selection guidance" in instructions
