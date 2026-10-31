from dataclasses import dataclass
from typing import get_args

from .contracts import ConceptKind, ConceptName, ModelingAnswer

# Each group names one required meaning; alternatives are acceptable labels.
_REQUIRED: dict[str, tuple[frozenset[ConceptName], frozenset[ConceptKind]]] = {
    "incoming_signal": (frozenset({"alert", "notification"}), frozenset({"entity"})),
    "response_case": (
        frozenset({"incident", "incident_case", "incident_response"}),
        frozenset({"entity"}),
    ),
    "assigned_person": (
        frozenset({"assignee"}),
        frozenset({"entity", "value", "entity|value"}),
    ),
    "response_state": (frozenset({"response_status"}), frozenset({"value"})),
}

# Admissible representations not required to satisfy the stated specification.
_OPTIONAL: dict[ConceptName, frozenset[ConceptKind]] = {
    "operator": frozenset({"entity", "value", "entity|value"}),
    "restoration_record": frozenset({"value"}),
    "monitored_resource": frozenset({"entity", "value", "entity|value"}),
    "investigation": frozenset({"value"}),
    "response_history": frozenset({"value"}),
}

_FORBIDDEN: frozenset[ConceptName] = frozenset(
    {
        "monitoring",
        "issue",
        "delivery",
        "triage",
        "user",
        "monitoring_rule",
        "assignment",
        "bug_fix",
        "detector",
        "task",
        "evidence",
        "recovery_operation",
        "investigation_result",
        "account",
    }
)
_REQUIRED_NAMES = frozenset(name for names, _ in _REQUIRED.values() for name in names)
assert not (_REQUIRED_NAMES & _OPTIONAL.keys())
assert not (_REQUIRED_NAMES & _FORBIDDEN)
assert not (_OPTIONAL.keys() & _FORBIDDEN)
assert _REQUIRED_NAMES | _OPTIONAL.keys() | _FORBIDDEN == set(get_args(ConceptName))


@dataclass(frozen=True, slots=True)
class Grade:
    selection_precision: float
    selection_recall: float
    selection_f1: float
    kind_accuracy: float
    missing: tuple[str, ...]
    extra: tuple[str, ...]
    duplicate: tuple[str, ...]
    wrong_kind: tuple[str, ...]
    optional: tuple[str, ...]
    exact: bool

    @property
    def mean(self) -> float:
        return round((self.selection_f1 + self.kind_accuracy) / 2, 4)


def grade(answer: ModelingAnswer) -> Grade:
    missing: list[str] = []
    extra: list[str] = []
    duplicate: list[str] = []
    wrong_kind: list[str] = []
    optional: list[str] = []
    classified: list[bool] = []
    matched = 0

    for meaning, (names, allowed_kinds) in _REQUIRED.items():
        selected = [node for node in answer.concepts if node.name in names]
        if not selected:
            missing.append(meaning)
            continue
        matched += 1
        classified.append(all(node.kind in allowed_kinds for node in selected))
        wrong_kind.extend(
            node.name for node in selected if node.kind not in allowed_kinds
        )
        duplicate.extend(node.name for node in selected[1:])

    for name, allowed_kinds in _OPTIONAL.items():
        selected = [node for node in answer.concepts if node.name == name]
        if not selected:
            continue
        optional.append(name)
        classified.append(all(node.kind in allowed_kinds for node in selected))
        wrong_kind.extend(
            node.name for node in selected if node.kind not in allowed_kinds
        )
        duplicate.extend(node.name for node in selected[1:])

    extra.extend(node.name for node in answer.concepts if node.name in _FORBIDDEN)
    false_positives = len(extra) + len(duplicate)
    false_negatives = len(missing)
    precision = (
        matched / (matched + false_positives) if matched + false_positives else 0.0
    )
    recall = matched / (matched + false_negatives) if matched + false_negatives else 0.0
    f1 = (
        2 * matched / (2 * matched + false_positives + false_negatives)
        if matched + false_positives + false_negatives
        else 0.0
    )
    kind_accuracy = sum(classified) / len(classified) if classified else 0.0

    return Grade(
        selection_precision=round(precision, 4),
        selection_recall=round(recall, 4),
        selection_f1=round(f1, 4),
        kind_accuracy=round(kind_accuracy, 4),
        missing=tuple(missing),
        extra=tuple(extra),
        duplicate=tuple(duplicate),
        wrong_kind=tuple(wrong_kind),
        optional=tuple(optional),
        exact=not (missing or extra or duplicate or wrong_kind),
    )
