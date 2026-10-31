from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector

from evals.concept_modeling.inference import ConceptModelingService


def test_concept_modeling_has_no_tools() -> None:
    registry = DefaultToolCollector().collect(
        [Capability(ConceptModelingService(), None)]
    )
    assert registry.get_all() == []
