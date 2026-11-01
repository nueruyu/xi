from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill

from .contracts import ModelingAnswer, ModelingProblem, OperationAnalysis

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    """Select concepts needed by the processing described in a modeling problem."""

    @infer
    async def elaborate(self, problem: ModelingProblem) -> OperationAnalysis:
        """Describe the concrete application operations required by each use case.

        Stay within the supplied requirements. Do not select or classify concepts.
        """
        ...

    @infer
    async def model(
        self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
    ) -> ModelingAnswer:
        """Select the concepts necessary for the given problem.

        Follow the problem's candidate names and classification definitions.
        Apply the skill's general selection guidance when one is provided.
        Return each selection with its classification and free-text reason.
        Do not return an implementation design.
        """
        ...
