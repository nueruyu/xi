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


@pytest.mark.parametrize("candidate", ["incident", "incident_response"])
def test_related_concepts_are_not_aliases(candidate: str) -> None:
    answer = reference()
    answer.concepts[1] = ConceptSelection.model_validate(
        {"name": candidate, "kind": "managed_entity"}
    )
    result = grade(answer)
    assert result.missing == ("response_case",)
    assert result.extra == (candidate,)
    assert result.duplicate == ()
    assert not result.exact


def test_selecting_related_meanings_is_extra_not_duplicate() -> None:
    answer = reference()
    answer.concepts.extend(
        [
            ConceptSelection(name="incident", kind="managed_entity"),
            ConceptSelection(name="incident_response", kind="managed_entity"),
        ]
    )
    result = grade(answer)
    assert result.extra == ("incident", "incident_response")
    assert result.duplicate == ()
    assert result.selection_recall == 1.0
    assert result.selection_f1 < 1.0


def test_duplicate_candidate_reduces_precision_and_f1() -> None:
    answer = reference()
    answer.concepts.append(
        ConceptSelection(name="incident_case", kind="managed_entity")
    )
    result = grade(answer)
    assert result.duplicate == ("incident_case",)
    assert result.extra == ()
    assert result.selection_recall == 1.0
    assert 0.0 < result.selection_f1 < 1.0
    assert not result.exact


def test_wrong_kind_is_separate_from_selection() -> None:
    answer = reference()
    answer.concepts[0] = ConceptSelection(name="alert", kind="entity_reference")
    result = grade(answer)
    assert result.selection_f1 == 1.0
    assert result.kind_accuracy == 0.8333
    assert result.joint_f1 == 0.8333
    assert result.wrong_kind == ("alert",)
    assert not result.exact


@pytest.mark.parametrize("candidate", ["operator", "monitored_resource"])
def test_removed_neutral_candidates_are_invalid(candidate: str) -> None:
    with pytest.raises(ValidationError):
        ConceptSelection.model_validate(
            {"name": candidate, "kind": "entity_reference"}
        )


def test_duplicate_kind_grading_is_order_independent() -> None:
    answer = reference()
    answer.concepts.append(ConceptSelection(name="alert", kind="entity_reference"))
    reversed_answer = ModelingAnswer(concepts=list(reversed(answer.concepts)))
    assert grade(answer) == grade(reversed_answer)
    assert grade(answer).wrong_kind == ("alert",)


@pytest.mark.parametrize(
    "candidate",
    [
        "restoration_record",
        "incident",
        "incident_response",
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


def test_problem_candidates_and_oracle_contract() -> None:
    assert CASE_ID == "incident_response_update_v4"
    options = get_args(ConceptName)
    assert len(options) == len(set(options)) == 32
    assert "operator" not in options
    assert "monitored_resource" not in options
    assert set(get_args(ModelKind)) == {
        "managed_entity",
        "entity_reference",
        "entity_snapshot",
        "value",
    }

    directory = Path(__file__).parents[1]
    problem_md = (directory / "problem.md").read_text(encoding="utf-8")
    candidates_md = (directory / "candidates.md").read_text(encoding="utf-8")
    assert problem_md.count("{candidates}") == 1
    assert "{candidates}" not in PROBLEM.description
    assert candidates_md in PROBLEM.description

    rows = re.findall(
        r"^\| \x60([a-z_]+)\x60 \| ([^|\n]+) \|$",
        candidates_md,
        flags=re.MULTILINE,
    )
    assert len(rows) == 32
    names = [name for name, description in rows]
    assert names == list(options)
    assert all(description.strip().endswith(".") for _, description in rows)
    assert len(set(names)) == len(names)
    assert "required" not in candidates_md.lower().split("| Candidate", 1)[-1]
    assert "managed_entity" not in candidates_md

    facts = PROBLEM.description.split("## Modeling task", 1)[0].lower()
    assert not any(
        term in facts
        for term in (
            "unique identifier",
            "primary key",
            "entity_snapshot",
            "entity_reference",
        )
    )
    skill = files("xi_core.skills").joinpath("concept_selection.md").read_text()
    assert all(
        not re.search(rf"\b{word}\b", skill.lower())
        for word in ("incident", "alert", "assignee", "restoration_record")
    )
    assert all(
        kind not in skill
        for kind in ("managed_entity", "entity_reference", "entity_snapshot")
    )

    oracle = (directory / "gold_rationale.md").read_text(encoding="utf-8")
    assert "No candidate is optional" in oracle
    for name in options:
        assert f"\x60{name}\x60" in oracle
    assert "unscored" not in grade(reference()).__dict__


def test_inference_result_fields_have_schema_descriptions() -> None:
    """Expose field meanings to structured-output schema consumers."""
    properties = ConceptSelection.model_json_schema()["properties"]
    assert properties["name"]["description"]
    assert properties["kind"]["description"]
    answer_properties = ModelingAnswer.model_json_schema()["properties"]
    assert answer_properties["concepts"]["description"]
