from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill

from .contracts import (
    DesignAnswer,
    DesignProblem,
    EvaluationResult,
    JudgingProblem,
)

infer = domain("xi.design_boundary_eval").infer


class DesignGenerationService:
    """Design the described inference mechanism."""

    @infer
    async def design(
        self, problem: DesignProblem, skill: ConceptSelectionSkill | None
    ) -> DesignAnswer:
        """Design the supplied mechanism from scratch in Python.

        Show only the essential Python code needed to communicate the design.
        Omit transport, persistence, validation, and other peripheral
        implementation details. Explain key design decisions
        and reasons briefly, without a long walkthrough.
        Ignore compatibility, modification costs, and other constraints.
        Apply the supplied skill's guidance only when one is present.
        """
        ...


class DesignEvaluationService:
    """Independently assess a proposed design using private criteria."""

    @infer
    async def judge(self, problem: JudgingProblem) -> EvaluationResult:
        """Assess each criterion using only the supplied answer and rubric.

        Follow the judging rules and return structured judgments.
        Do not add criteria or compute a total score.
        """
        ...
