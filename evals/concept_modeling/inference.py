from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill

from .contracts import ModelingAnswer, ModelingProblem

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    """Select application-specific business concepts from a modeling problem."""

    @infer
    async def model(
        self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
    ) -> ModelingAnswer:
        """Select the business concepts necessary for the given problem.

        Follow the problem's candidate names and classification definitions.
        Apply the skill's general selection guidance when one is provided.
        Return the structured selection, not an implementation design.
        """
        ...
