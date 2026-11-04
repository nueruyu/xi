from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill

from .contracts import (
    AnalysisAnswer,
    EvaluationResult,
    JudgingProblem,
    ModelingProblem,
)

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    """Analyze the processes and concepts implied by the supplied requirements."""

    @infer
    async def model(
        self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
    ) -> AnalysisAnswer:
        """Analyze the requirements and describe the necessary processes,
        concepts, their roles, and their relationships in free text.

        Apply the supplied skill's general guidance only when one is present.
        Do not produce a software implementation design.
        """
        ...


class ConceptEvaluationService:
    """Independently evaluate a generated analysis against private criteria."""

    @infer
    async def judge(self, problem: JudgingProblem) -> EvaluationResult:
        """Evaluate each criterion using only the response and rubric provided.

        Follow the supplied judging rules and return structured judgments.
        Do not add criteria or compute a total score.
        """
        ...
