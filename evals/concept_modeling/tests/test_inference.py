import inspect
from dataclasses import asdict
from importlib.resources import files

from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling.inference import (
    DesignEvaluationService,
    DesignGenerationService,
)
from evals.concept_modeling.legacy_inference import (
    DesignEvaluationService as LegacyDesignEvaluationService,
)
from evals.concept_modeling.legacy_inference import (
    DesignGenerationService as LegacyDesignGenerationService,
)
from evals.concept_modeling.run import read_skill


def test_design_review_has_no_tools() -> None:
    registry = DefaultToolCollector().collect(
        [
            Capability(DesignGenerationService(), None),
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


def test_inference_methods_separate_generation_and_judging() -> None:
    generation = inspect.getdoc(DesignGenerationService.design)
    judgment = inspect.getdoc(DesignEvaluationService.judge)
    assert generation is not None
    assert "from scratch" in generation
    assert "essential Python code" in generation
    assert "peripheral" in generation
    assert "implementation details" in generation
    assert "reasons briefly" in generation
    assert "Ignore compatibility" in generation
    assert "conceptual boundary" not in generation
    assert "class splitting" not in generation
    assert "supplied skill's guidance" in generation
    assert judgment is not None
    assert "structured judgments" in judgment
    assert "Do not add criteria" in judgment


def test_restored_inference_generator_and_judge_prompts() -> None:
    generation = inspect.getdoc(LegacyDesignGenerationService.design)
    judgment = inspect.getdoc(LegacyDesignEvaluationService.judge)
    assert generation is not None
    assert "Present the main code and explain the design." in generation
    assert "Show only the essential Python code" not in generation
    assert judgment is not None
    assert "Do not add criteria" in judgment
