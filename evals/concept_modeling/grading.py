from dataclasses import dataclass
from typing import get_args

from .contracts import ConceptName, ModelingAnswer, ModelKind

_REQUIRED: dict[str, tuple[frozenset[ConceptName], ModelKind]] = {
    "incoming_report": (frozenset({"alert"}), "entity_snapshot"),
    "response_case": (
        frozenset({"incident", "incident_case", "incident_response"}),
        "managed_entity",
    ),
    "investigator": (frozenset({"assignee"}), "entity_reference"),
    "response_state": (frozenset({"response_status"}), "value"),
    "restoration_time": (frozenset({"restoration_time"}), "value"),
    "restoration_description": (frozenset({"restoration_description"}), "value"),
}

_UNSCORED = frozenset({"operator", "monitored_resource"})
_REQUIRED_NAMES = frozenset(name for names, _ in _REQUIRED.values() for name in names)
_EXCLUDED = frozenset(get_args(ConceptName)) - _REQUIRED_NAMES - _UNSCORED
assert not (_REQUIRED_NAMES & _UNSCORED)
assert len(_REQUIRED_NAMES) == 8 and len(_UNSCORED) == 2 and len(_EXCLUDED) == 24


def _f1(tp: int, fp: int, fn: int) -> float:
    denom = 2 * tp + fp + fn
    return round(2 * tp / denom, 4) if denom else 0.0


@dataclass(frozen=True, slots=True)
class Grade:
    selection_precision: float
    selection_recall: float
    selection_f1: float
    kind_accuracy: float
    joint_f1: float
    missing: tuple[str, ...]
    extra: tuple[str, ...]
    duplicate: tuple[str, ...]
    wrong_kind: tuple[str, ...]
    unscored: tuple[str, ...]
    exact: bool

    @property
    def score(self) -> float:
        return self.joint_f1


def grade(answer: ModelingAnswer) -> Grade:
    missing: list[str] = []
    duplicates: list[str] = []
    wrong_kinds: list[str] = []
    found = 0
    correctly_classified = 0

    for meaning, (names, required_kind) in _REQUIRED.items():
        selected = sorted(
            (node for node in answer.concepts if node.name in names),
            key=lambda node: node.name,
        )
        if not selected:
            missing.append(meaning)
            continue
        found += 1
        duplicates.extend(node.name for node in selected[1:])
        wrong_kinds.extend(node.name for node in selected if node.kind != required_kind)
        if all(node.kind == required_kind for node in selected):
            correctly_classified += 1

    for name in sorted(_UNSCORED):
        selected = [node for node in answer.concepts if node.name == name]
        duplicates.extend(node.name for node in selected[1:])

    extra = sorted(node.name for node in answer.concepts if node.name in _EXCLUDED)
    unscored = sorted({node.name for node in answer.concepts if node.name in _UNSCORED})
    selection_fp = len(extra) + len(duplicates)
    selection_fn = len(missing)
    selection_precision = (
        found / (found + selection_fp) if found + selection_fp else 0.0
    )
    selection_recall = found / len(_REQUIRED)
    selection_f1 = _f1(found, selection_fp, selection_fn)
    kind_accuracy = correctly_classified / found if found else 0.0
    wrong_groups = found - correctly_classified
    joint_f1 = _f1(
        correctly_classified,
        selection_fp + wrong_groups,
        selection_fn + wrong_groups,
    )

    return Grade(
        selection_precision=round(selection_precision, 4),
        selection_recall=round(selection_recall, 4),
        selection_f1=selection_f1,
        kind_accuracy=round(kind_accuracy, 4),
        joint_f1=joint_f1,
        missing=tuple(sorted(missing)),
        extra=tuple(extra),
        duplicate=tuple(sorted(duplicates)),
        wrong_kind=tuple(sorted(wrong_kinds)),
        unscored=tuple(unscored),
        exact=not (missing or extra or duplicates or wrong_kinds),
    )
