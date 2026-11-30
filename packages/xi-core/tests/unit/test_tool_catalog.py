from typing import Any

import pytest
from xi_core.application.run import ToolCatalog
from xi_core.domain.tool_execution import ToolAccess


def test_registration_requires_an_explicit_access_classification() -> None:
    catalog = ToolCatalog()
    incomplete: dict[str, Any] = {}
    with pytest.raises(TypeError, match="access"):
        catalog.register("edit", str, **incomplete)
    assert list(catalog) == []
    catalog.register("edit", str, access=ToolAccess.EXCLUSIVE_WORKSPACE)
    with pytest.raises(ValueError, match="already registered"):
        catalog.register("edit", str, access=ToolAccess.INDEPENDENT)
    [(operation, handler)] = catalog
    assert operation.access == ToolAccess.EXCLUSIVE_WORKSPACE and handler is str
