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
    """Propose a refactoring of the supplied design."""

    @infer
    async def review(
        self, problem: DesignProblem, skill: ConceptSelectionSkill | None
    ) -> AnalysisAnswer:
        """Propose the ideal refactoring and explain the changes in free text.

        Ignore migration costs, compatibility requirements, and implementation
        constraints. Leave unchanged anything you consider appropriate.
        Apply the supplied skill's guidance only when one is present.
        """
        ...


class DesignEvaluationService:
    """Independently assess the refactoring using private criteria."""

    @infer
    async def judge(self, problem: JudgingProblem) -> EvaluationResult:
        """Assess each criterion using only the supplied answer and rubric.

        Follow the judging rules and return structured judgments.
        Do not add criteria or compute a total score.
        """
        ...
