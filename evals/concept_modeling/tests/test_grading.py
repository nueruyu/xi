import re
from importlib.resources import files
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from evals.concept_modeling.case import CASE_ID, PROBLEM
from evals.concept_modeling.contracts import (
    ConceptName,
    ConceptSelection,
    ModelingAnswer,
    ModelKind,
)
from evals.concept_modeling.grading import grade


def reference() -> ModelingAnswer:
    return ModelingAnswer(
        concepts=[
            ConceptSelection(name="alert", kind="entity_snapshot"),
            ConceptSelection(name="incident_case", kind="managed_entity"),
            ConceptSelection(name="assignee", kind="entity_reference"),
            ConceptSelection(name="response_status", kind="value"),
            ConceptSelection(name="restoration_time", kind="value"),
            ConceptSelection(name="restoration_description", kind="value"),
        ]
    )


def test_reference_exact() -> None:
    score = grade(reference())
    assert score.exact
    assert score.score == score.joint_f1 == 1.0
    assert score.selection_f1 == score.kind_accuracy == 1.0


@pytest.mark.parametrize("alias", ["incident_case", "incident", "incident_response"])
def test_case_aliases(alias: str) -> None:
    answer = reference()
    answer.concepts[1] = ConceptSelection.model_validate(
        {"name": alias, "kind": "managed_entity"}
    )
    assert grade(answer).exact


def test_alias_redundancy_does_not_erase_other_matches() -> None:
    answer = reference()
    answer.concepts.append(ConceptSelection(name="incident", kind="managed_entity"))
    result = grade(answer)
    assert result.duplicate == ("incident_case",)
    assert 0 < result.selection_f1 < 1
    assert result.selection_recall == 1.0
    assert not result.exact
    assert grade(ModelingAnswer(concepts=list(reversed(answer.concepts)))) == result


def test_wrong_kind_is_separate_from_selection() -> None:
    answer = reference()
    answer.concepts[0] = ConceptSelection(name="alert", kind="entity_reference")
    result = grade(answer)
    assert result.selection_f1 == 1.0
    assert result.kind_accuracy == 0.8333
    assert result.joint_f1 == 0.8333
    assert result.wrong_kind == ("alert",)
    assert not result.exact


def test_unscored_concepts_never_increase_or_decrease_scores() -> None:
    baseline = grade(reference())
    for kind in get_args(ModelKind):
        answer = reference()
        answer.concepts.extend(
            [
                ConceptSelection.model_validate({"name": "operator", "kind": kind}),
                ConceptSelection.model_validate(
                    {"name": "monitored_resource", "kind": kind}
                ),
            ]
        )
        result = grade(answer)
        assert result.score == baseline.score
        assert result.selection_f1 == baseline.selection_f1
        assert result.kind_accuracy == baseline.kind_accuracy
        assert result.exact
        assert result.unscored == ("monitored_resource", "operator")


def test_unscored_duplicates_still_penalized() -> None:
    answer = reference()
    answer.concepts += [
        ConceptSelection(name="operator", kind="value"),
        ConceptSelection(name="operator", kind="entity_reference"),
    ]
    result = grade(answer)
    assert result.duplicate == ("operator",)
    assert result.score < 1.0


@pytest.mark.parametrize(
    "candidate",
    [
        "restoration_record",
        "database",
        "table",
        "dto",
        "command",
        "service",
        "entity",
        "monitoring",
        "delivery",
        "bug_fix",
        "notification",
        "investigation",
    ],
)
def test_excluded_concept_penalty(candidate: str) -> None:
    answer = reference()
    answer.concepts.append(
        ConceptSelection.model_validate({"name": candidate, "kind": "value"})
    )
    result = grade(answer)
    assert result.extra == (candidate,)
    assert result.score < 1.0
    assert result.selection_precision < 1.0


def test_missing_concept_penalty() -> None:
    answer = reference()
    answer.concepts = [x for x in answer.concepts if x.name != "restoration_time"]
    result = grade(answer)
    assert result.missing == ("restoration_time",)
    assert result.selection_recall == 0.8333
    assert result.score < 1.0


def test_empty_answer() -> None:
    result = grade(ModelingAnswer(concepts=[]))
    assert not result.exact
    assert len(result.missing) == 6
    assert result.selection_f1 == result.kind_accuracy == result.score == 0.0


def test_old_contract_is_rejected() -> None:
    for kind in ("entity", "value|entity", "entity|value", "external_record"):
        with pytest.raises(ValidationError):
            ConceptSelection.model_validate({"name": "alert", "kind": kind})
    with pytest.raises(ValidationError):
        ConceptSelection.model_validate({"name": "new_item", "kind": "value"})
    with pytest.raises(ValidationError):
        ModelingAnswer.model_validate({"concepts": [], "relations": []})


def test_problem_and_skill_markdown_are_external_and_generic() -> None:
    assert CASE_ID == "incident_response_update_v3"
    assert len(get_args(ConceptName)) == 34
    assert set(get_args(ModelKind)) == {
        "managed_entity",
        "entity_reference",
        "entity_snapshot",
        "value",
    }
    problem_md = Path(__file__).parents[1].joinpath("problem.md").read_text()
    assert problem_md.count("{candidates}") == 1
    assert "{candidates}" not in PROBLEM.description
    for name in get_args(ConceptName):
        assert f"- `{name}`" in PROBLEM.description
    facts = PROBLEM.description.split("## Modeling task", 1)[0].lower()
    assert not any(
        x in facts
        for x in (
            "unique identifier",
            "primary key",
            "entity_snapshot",
            "entity_reference",
        )
    )
    skill = files("xi_core.skills").joinpath("concept_selection.md").read_text()
    assert skill and all(
        not re.search(rf"\b{word}\b", skill.lower())
        for word in (
            "incident",
            "alert",
            "assignee",
            "restoration_record",
        )
    )
    oracle = Path(__file__).parents[1].joinpath("gold_rationale.md").read_text()
    assert "restoration_record" in oracle
    assert all(
        kind not in skill
        for kind in ("managed_entity", "entity_reference", "entity_snapshot")
    )


def test_inference_result_fields_have_schema_descriptions() -> None:
    """Expose field meanings to structured-output schema consumers."""
    properties = ConceptSelection.model_json_schema()["properties"]
    assert properties["name"]["description"]
    assert properties["kind"]["description"]
    answer_properties = ModelingAnswer.model_json_schema()["properties"]
    assert answer_properties["concepts"]["description"]
