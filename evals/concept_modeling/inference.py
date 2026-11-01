from sefios import domain

from .contracts import ModelingAnswer, ModelingProblem

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    @infer
    async def model(
        self, problem: ModelingProblem, skill: str | None
    ) -> ModelingAnswer: ...
