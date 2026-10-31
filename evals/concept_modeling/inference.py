from sefios import domain
from xi_core.skills.concept_boundary import ConceptBoundarySkill

from .contracts import ModelingAnswer, ModelingProblem

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    @infer
    async def model(
        self, problem: ModelingProblem, skill: ConceptBoundarySkill | None
    ) -> ModelingAnswer:
        """Select the required concepts and classify their identity semantics.

        Use only the options in the problem. Omit concepts that are not needed.
        Apply the provided skill when present. Return no implementation design.
        """
        ...
