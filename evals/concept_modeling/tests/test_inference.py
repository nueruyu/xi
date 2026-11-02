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
        "## 2. Classify concept roles",
        "## 3. Verify necessity and sufficiency",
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


def test_skill_v5_extracts_implicit_concepts_and_classifies_roles() -> None:
    guidance = read_skill().guidance
    extraction = guidance.split("## 1. Extract concepts", 1)[1].split(
        "## 2. Classify concept roles", 1
    )[0]
    roles = guidance.split("## 2. Classify concept roles", 1)[1].split(
        "## 3. Verify necessity and sufficiency", 1
    )[0]
    verification = guidance.split("## 3. Verify necessity and sufficiency", 1)[1]

    assert [line for line in extraction.splitlines() if line.startswith("### ")] == [
        "### 1. Understand the process",
        "### 2. Identify required information and subjects",
        "### 3. Derive implicit prerequisites",
        "### 4. Extract concepts from meaning",
    ]
    assert "what information must be read or compared" in extraction
    assert "even when they are not explicitly mentioned" in extraction
    assert "Check whether the operation could be performed without them" in extraction
    assert all(
        perspective in extraction
        for perspective in (
            "**Meaning:**",
            "**Distinctness:**",
            "**Level of abstraction:**",
            "**Conceptual layer:**",
            "**Independence from names and representations:**",
        )
    )
    assert "could be represented as an attribute of another concept" in extraction
    assert "Exclude mere implementation mechanisms" in extraction
    assert "Do not add speculative concepts" in extraction
    assert "Does the process need to change the subject's state?" in roles
    assert "Are attributes other than the subject's identity also needed?" in roles
    assert "the nature of the subject itself" in roles
    assert "missing necessary concepts, overlapping meanings" in verification


def test_inference_method_has_task_and_skill_docstring() -> None:
    instructions = inspect.getdoc(ConceptModelingService.model)
    assert instructions is not None
    assert "problem's candidate names and classification definitions" in instructions
    assert "skill's general selection guidance" in instructions
