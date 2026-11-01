from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill
from xi_core.skills.operation_elaboration import OperationElaborationSkill

from .contracts import ModelingAnswer, ModelingProblem, OperationAnalysis

infer = domain("xi.concept_modeling_eval").infer


class ConceptModelingService:
    """Select concepts needed by the processing described in a modeling problem."""

    @infer
    async def elaborate(
        self, problem: ModelingProblem, skill: OperationElaborationSkill
    ) -> OperationAnalysis:
        """Describe the concrete operations and information required by each use case.

        Follow the supplied problem and the skill's extraction guidance.
        Return structured operations, not concepts or implementation design.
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
