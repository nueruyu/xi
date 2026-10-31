from sefios import domain
from xi_core.skills.concept_boundary import ConceptBoundarySkill

from .contracts import ModelingAnswer, ModelingProblem

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    @infer
    async def model(
        self, problem: ModelingProblem, skill: ConceptBoundarySkill | None
    ) -> ModelingAnswer:
        """Model the application's concepts from the problem using only its options.

        For each selected concept, return its kind, attributes, and operations.
        Return the relationships between selected concepts. Do not create classes.
        Apply the skill when one is provided. Do not add unsupported concepts.
        """
        ...
