import inspect
from dataclasses import asdict
from importlib.resources import files

from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling.inference import (
    ConceptEvaluationService,
    ConceptModelingService,
)
from evals.concept_modeling.run import read_skill


def test_concept_modeling_has_no_tools() -> None:
    registry = DefaultToolCollector().collect(
        [
            Capability(ConceptModelingService(), None),
            Capability(ConceptEvaluationService(), None),
        ]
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
    assert skill.guidance.startswith("# Concept Extraction and Integration")
    assert [line for line in skill.guidance.splitlines() if line.startswith("## ")] == [
        "## 1. Extract concepts from each process",
        "## 2. Integrate concepts across processes",
        "## 3. Verify necessity, sufficiency, and boundaries",
        "## 4. Evaluation criteria",
        "## Core principles",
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


def test_skill_v6_reconstructs_concepts_across_processes() -> None:
    guidance = read_skill().guidance
    extraction, _, later = guidance.partition(
        "## 2. Integrate concepts across processes"
    )
    integration, _, later = later.partition(
        "## 3. Verify necessity, sufficiency, and boundaries"
    )
    validation, _, evaluation = later.partition("## 4. Evaluation criteria")

    assert [line for line in extraction.splitlines() if line.startswith("### ")] == [
        "### 1.1. Determine the meaning of the process",
        "### 1.2. Identify the concepts that compose the process",
        "### 1.3. Identify each concept's role and required aspects",
        "### 1.4. Clarify each concept's meaning and boundaries",
    ]
    assert "Treat the process itself as a concept" in extraction
    assert "implicitly necessary" in extraction
    assert "what part of the required process could not take place" in extraction
    assert all(
        heading in extraction
        for heading in (
            "**Identity**",
            "**Information access**",
            "**State and change**",
            "**Relationships**",
            "**Necessity**",
            "**Conceptual layer:**",
        )
    )

    assert "### 2.1. Determine correspondences between concepts" in integration
    assert "### 2.2. Integrate the aspects of corresponding concepts" in integration
    assert "### 2.3. Decide when to integrate or separate concepts" in integration
    assert "### 2.4. Determine the integrated conceptual structure" in integration
    assert "Do not merge concepts solely because they share a name" in integration
    assert "Do not simply add up role classifications" in integration
    assert "do not separate concepts based on differences in information alone" in (
        integration
    )
    assert "a particular class design or implementation method" in integration

    assert all(
        heading in validation
        for heading in (
            "### 3.1. Completeness",
            "### 3.2. Necessity",
            "### 3.3. Consistency of identity and boundaries",
            "### 3.4. Accuracy of roles",
            "### 3.5. Elimination of unnecessary concepts",
        )
    )
    assert "changing a relationship to that subject" in validation
    assert "not only from the final list of concepts" in evaluation
    assert "If this concept were merged, separated, or removed" in evaluation
    assert "the purpose of the analysis" in guidance
    assert "application" not in guidance.lower()


def test_inference_methods_separate_generation_from_judging() -> None:
    generation = inspect.getdoc(ConceptModelingService.model)
    judgment = inspect.getdoc(ConceptEvaluationService.judge)
    assert generation is not None
    assert "free text" in generation
    assert "candidate names" not in generation
    assert "supplied skill's general guidance" in generation
    assert judgment is not None
    assert "structured judgments" in judgment
    assert "Do not add criteria" in judgment
