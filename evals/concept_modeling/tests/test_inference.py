import inspect
from dataclasses import asdict
from importlib.resources import files

from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling.inference import (
    DesignEvaluationService,
    DesignReviewService,
)
from evals.concept_modeling.run import read_skill


def test_design_review_has_no_tools() -> None:
    registry = DefaultToolCollector().collect(
        [
            Capability(DesignReviewService(), None),
            Capability(DesignEvaluationService(), None),
        ]
    )
    assert registry.get_all() == []


def test_skill_is_typed_and_unchanged_by_benchmark() -> None:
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
        for term in ("InferenceManager", "InferenceAPICall", "InferenceRun")
    )


def test_skill_v6_preserves_separation_and_integration_checks() -> None:
    guidance = read_skill().guidance
    assert "identity" in guidance.lower()
    assert "Do not merge concepts solely because they share a name" in guidance
    assert "do not separate concepts based on differences in information alone" in (
        guidance
    )
    assert "a particular class design or implementation method" in guidance
    assert "If this concept were merged, separated, or removed" in guidance


def test_inference_methods_separate_review_and_judging() -> None:
    generation = inspect.getdoc(DesignReviewService.review)
    judgment = inspect.getdoc(DesignEvaluationService.judge)
    assert generation is not None
    assert "free text" in generation
    assert "ideal refactoring" in generation
    assert "Ignore migration costs" in generation
    assert "conceptual boundary" not in generation
    assert "class splitting" not in generation
    assert "supplied skill's general guidance" in generation
    assert judgment is not None
    assert "structured judgments" in judgment
    assert "Do not add criteria" in judgment
