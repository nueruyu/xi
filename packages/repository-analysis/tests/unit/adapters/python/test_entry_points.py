import pytest
from repository_analysis.adapters.python._rules import _is_private_import


@pytest.mark.parametrize(
    ("importer", "target", "private"),
    [
        ("core.session.hooks", "core.session._dto", False),
        ("api.routes", "core.session", False),
        ("api.routes", "core.session.variants", False),
        ("api.routes", "core.session.variants._internal", True),
        ("api.routes", "core.session._dto", True),
        ("api.routes", "core.session.exceptions", True),
        ("api.routes", "sdk._internal", False),
    ],
)
def test_each_additional_entry_point_is_exact(
    importer: str, target: str, private: bool
) -> None:
    units = {"core.session"}
    public_modules = {"core.session.variants"}
    assert _is_private_import(importer, target, units, public_modules) == private
