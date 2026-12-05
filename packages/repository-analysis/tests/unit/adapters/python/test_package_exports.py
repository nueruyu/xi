from pathlib import Path

import pytest
from repository_analysis.adapters.python._rules import _non_private_reexports


@pytest.mark.parametrize(
    ("module", "source", "violations"),
    [
        ("model.py", 'from .model import Model\n__all__ = ["Model"]\n', 1),
        (
            "model.py",
            'from example.model import Model as PublicModel\n__all__ = ("PublicModel",)\n',
            1,
        ),
        ("model.py", "from .model import Model as Model\n", 1),
        (
            "model.py",
            "from .model import Model\n\ndef use_model(): return Model()\n",
            0,
        ),
        ("model.py", "from .model import Model as Model\n__all__ = []\n", 0),
        ("_model.py", 'from ._model import Model\n__all__ = ["Model"]\n', 0),
        ("_cases/create.py", "from ._cases.create import Create as Create\n", 0),
        ("cases/create.py", "from .cases.create import Create as Create\n", 1),
        ("api/__init__.py", "from .api import Model as Model\n", 0),
    ],
)
def test_only_flags_explicit_reexports_from_non_private_implementation_files(
    tmp_path: Path, module: str, source: str, violations: int
) -> None:
    package = tmp_path / "example"
    package.mkdir()
    implementation = package / module
    implementation.parent.mkdir(parents=True, exist_ok=True)
    implementation.touch()
    init = package / "__init__.py"
    init.write_text(source, encoding="utf-8")
    assert len(_non_private_reexports(init, tmp_path)) == violations
