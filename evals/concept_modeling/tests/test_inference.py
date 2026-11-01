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


def test_inference_method_has_task_and_skill_docstring() -> None:
    instructions = inspect.getdoc(ConceptModelingService.model)
    assert instructions is not None
    assert "problem's candidate names and classification definitions" in instructions
    assert "skill's general selection guidance" in instructions
