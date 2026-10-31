from typing import get_args

import pytest
from pydantic import ValidationError
from xi_core.skills.concept_boundary import SKILL_V0

from evals.concept_modeling.case import CASE_ID, PROBLEM
from evals.concept_modeling.contracts import (
    ConceptKind,
    ConceptName,
    ConceptSelection,
    ModelingAnswer,
)
from evals.concept_modeling.grading import grade


def example_answer() -> ModelingAnswer:
    return ModelingAnswer(
        concepts=[
            ConceptSelection(name="alert", kind="entity"),
            ConceptSelection(name="incident_case", kind="entity"),
            ConceptSelection(name="assignee", kind="entity|value"),
            ConceptSelection(name="response_status", kind="value"),
        ]
    )


def test_reference_answer() -> None:
    result = grade(example_answer())
    assert result.exact and result.mean == 1.0
    assert result.selection_f1 == result.kind_accuracy == 1.0


@pytest.mark.parametrize("signal", ["alert", "notification"])
@pytest.mark.parametrize("case", ["incident_case", "incident", "incident_response"])
def test_acceptable_names(signal: str, case: str) -> None:
    answer = example_answer()
    answer.concepts[0] = ConceptSelection.model_validate(
        {"name": signal, "kind": "entity"}
    )
    answer.concepts[1] = ConceptSelection.model_validate(
        {"name": case, "kind": "entity"}
    )
    assert grade(answer).exact


@pytest.mark.parametrize("kind", ["entity", "value", "entity|value"])
def test_assignee_allows_both_representations(kind: ConceptKind) -> None:
    answer = example_answer()
    answer.concepts[2].kind = kind
    assert grade(answer).exact


def test_alias_duplicates_reduce_f1_without_erasing_other_matches() -> None:
    answer = example_answer()
    answer.concepts.append(ConceptSelection(name="incident", kind="entity"))
    result = grade(answer)
    assert result.duplicate == ("incident",)
    assert 0 < result.selection_f1 < 1
    assert result.selection_recall == 1.0
    assert not result.exact


def test_duplicate_kind_grading_does_not_depend_on_order() -> None:
    answer = example_answer()
    answer.concepts.append(ConceptSelection(name="incident", kind="value"))
    reversed_answer = ModelingAnswer(concepts=list(reversed(answer.concepts)))
    assert grade(answer).kind_accuracy == grade(reversed_answer).kind_accuracy
    assert grade(answer).mean == grade(reversed_answer).mean


def test_literal_duplicates_reduce_f1() -> None:
    answer = example_answer()
    answer.concepts.append(ConceptSelection(name="alert", kind="entity"))
    result = grade(answer)
    assert result.duplicate == ("alert",)
    assert result.selection_f1 < 1


def test_unsupported_candidates_reduce_precision() -> None:
    answer = example_answer()
    answer.concepts.extend(
        [
            ConceptSelection(name="monitoring", kind="entity"),
            ConceptSelection(name="delivery", kind="value"),
            ConceptSelection(name="bug_fix", kind="value"),
        ]
    )
    result = grade(answer)
    assert result.extra == ("monitoring", "delivery", "bug_fix")
    assert result.selection_recall == 1.0
    assert result.selection_precision < 1.0
    assert not result.exact


def test_missing_concept_reduces_recall() -> None:
    answer = example_answer()
    answer.concepts = [
        node for node in answer.concepts if node.name != "response_status"
    ]
    result = grade(answer)
    assert result.missing == ("response_state",)
    assert result.selection_recall == 0.75
    assert not result.exact


def test_wrong_kind_does_not_change_concept_selection_score() -> None:
    answer = example_answer()
    answer.concepts[0].kind = "value"
    result = grade(answer)
    assert result.selection_f1 == 1.0
    assert result.kind_accuracy < 1.0
    assert result.wrong_kind == ("alert",)
    assert not result.exact


def test_entity_or_value_is_not_a_wildcard_for_required_entities() -> None:
    answer = example_answer()
    answer.concepts[1].kind = "entity|value"
    assert grade(answer).wrong_kind == ("incident_case",)


def test_admissible_optional_concepts_are_neutral_to_selection() -> None:
    answer = example_answer()
    answer.concepts.extend(
        [
            ConceptSelection(name="operator", kind="value"),
            ConceptSelection(name="restoration_record", kind="value"),
            ConceptSelection(name="monitored_resource", kind="entity|value"),
            ConceptSelection(name="investigation", kind="value"),
            ConceptSelection(name="response_history", kind="value"),
        ]
    )
    result = grade(answer)
    assert result.exact
    assert result.selection_f1 == 1.0
    assert set(result.optional) == {
        "operator",
        "restoration_record",
        "monitored_resource",
        "investigation",
        "response_history",
    }


def test_optional_kind_is_checked() -> None:
    answer = example_answer()
    answer.concepts.append(ConceptSelection(name="investigation", kind="entity"))
    result = grade(answer)
    assert result.selection_f1 == 1.0
    assert result.wrong_kind == ("investigation",)
    assert not result.exact


def test_unselected_all_is_not_exact() -> None:
    result = grade(ModelingAnswer(concepts=[]))
    assert result.selection_f1 == 0.0
    assert len(result.missing) == 4
    assert not result.exact


def test_candidate_contract() -> None:
    assert CASE_ID == "incident_response_concepts_v2"
    assert len(PROBLEM.concept_options) == 26
    assert set(PROBLEM.concept_options) == set(get_args(ConceptName))
    assert set(get_args(ConceptKind)) == {"entity", "value", "entity|value"}
    assert "固有の識別子" not in PROBLEM.description
    assert "個別に管理する要件はない" not in PROBLEM.description
    assert (
        "関係するものをまとめ" in PROBLEM.description
        or "関連するものをまとめ" in PROBLEM.description
    )
    instructions = " ".join(
        (*SKILL_V0.identification, *SKILL_V0.responsibility, *SKILL_V0.verification)
    ).lower()
    assert all(word not in instructions for word in ("alert", "incident", "assignee"))


def test_invalid_candidate_and_kind() -> None:
    with pytest.raises(ValidationError):
        ConceptSelection.model_validate({"name": "unexpected", "kind": "entity"})
    with pytest.raises(ValidationError):
        ConceptSelection.model_validate({"name": "alert", "kind": "managed"})
    with pytest.raises(ValidationError):
        ModelingAnswer.model_validate({"concepts": [], "relations": []})


def test_order_independence() -> None:
    answer = example_answer()
    reversed_answer = ModelingAnswer(concepts=list(reversed(answer.concepts)))
    result = grade(reversed_answer)
    assert result.exact and result.mean == 1.0


def test_gold_document_partition_and_grader_agree() -> None:
    import re
    from pathlib import Path

    document = (Path(__file__).parents[1] / "gold_rationale.md").read_text()
    required_text = document.split("## Required meanings\n", 1)[1].split(
        "## Admissible but not required\n", 1
    )[0]
    optional_text = document.split("## Admissible but not required\n", 1)[1].split(
        "## Outside this application's necessary concept set\n", 1
    )[0]
    forbidden_text = document.split(
        "## Outside this application's necessary concept set\n", 1
    )[1].split("## Limits\n", 1)[0]
    required = [
        (meaning, re.findall(r"`([^`]+)`", names), re.findall(r"`([^`]+)`", kinds))
        for meaning, names, kinds in re.findall(
            r"^- `([^`]+)`: (.*?); kind ([^\n]+)\.",
            required_text,
            flags=re.M | re.S,
        )
    ]
    optional = re.findall(r"^- `([^`]+)`: (any kind|`value`);", optional_text, re.M)
    forbidden = re.findall(r"^- `([^`]+)`: ", forbidden_text, re.M)
    required_names = [name for _, names, _ in required for name in names]
    optional_names = [name for name, _ in optional]
    assert len(required) == 4 and len(required_names) == 7
    assert len(optional_names) == 5 and len(forbidden) == 14
    all_names = required_names + optional_names + forbidden
    assert len(all_names) == len(set(all_names)) == 26
    assert set(all_names) == set(PROBLEM.concept_options)

    # Check the documented partition and kinds through the public grader.
    for name in all_names:
        for kind in get_args(ConceptKind):
            result = grade(
                ModelingAnswer(
                    concepts=[
                        ConceptSelection.model_validate({"name": name, "kind": kind})
                    ]
                )
            )
            if name in required_names:
                meaning, _, kinds = next(
                    group for group in required if name in group[1]
                )
                assert result.selection_precision == 1.0
                assert result.selection_recall == 0.25
                assert result.selection_f1 == 0.4
                assert set(result.missing) == {g[0] for g in required} - {meaning}
                assert result.kind_accuracy == float(kind in kinds)
                assert result.extra == result.optional == ()
            elif name in optional_names:
                allowed = next(
                    kinds for candidate, kinds in optional if candidate == name
                )
                assert result.selection_f1 == 0.0
                assert len(result.missing) == 4
                assert result.optional == (name,)
                assert result.extra == ()
                assert result.kind_accuracy == float(
                    allowed == "any kind" or kind == "value"
                )
            else:
                assert result.selection_f1 == result.kind_accuracy == 0.0
                assert len(result.missing) == 4
                assert result.extra == (name,)
                assert result.optional == ()
            assert result.duplicate == ()
            assert result.wrong_kind == (
                (name,) if result.kind_accuracy == 0 and name not in forbidden else ()
            )
            assert not result.exact
