from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill

from .contracts import (
    AnalysisAnswer,
    DesignProblem,
    EvaluationResult,
    JudgingProblem,
)

infer = domain("xi.design_boundary_eval").infer


class DesignReviewService:
    """Assess the conceptual boundaries expressed by a proposed design."""

    @infer
    async def review(
        self, problem: DesignProblem, skill: ConceptSelectionSkill | None
    ) -> AnalysisAnswer:
        """Evaluate the supplied design against its requirements in free text.

        State whether the design is valid, invalid, or underdetermined.
        Explain any conceptual boundary error, its consequences, and minimal repair.
        Do not recommend class splitting merely to increase the number of classes.
        Apply the supplied skill's general guidance only when one is present.
        """
        ...


class DesignEvaluationService:
    """Independently assess a review using case-specific hidden criteria."""

    @infer
    async def judge(self, problem: JudgingProblem) -> EvaluationResult:
        """Assess each criterion using only the supplied review and rubric.

        Follow the judging rules and return structured judgments.
        Do not add criteria or compute a total score.
        """
        ...
