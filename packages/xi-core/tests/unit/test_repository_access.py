import pytest
from xi_core.domain.repository_access import (
    Decision,
    RepositoryOperation,
    RepositoryPolicy,
)

_REPOS = ["example/one", "example/two"]
_ENVIRONMENT = """
[repositories."example/one"]
read = "deny"
push.session_branch = "allow"
push.other_branches = "ask"
"""
_OVERRIDE = """
[repositories."example/one"]
read = "allow"
push.session_branch = "ask"
"""


@pytest.mark.parametrize(
    ("repository", "operation", "session_branch", "expected"),
    [
        ("example/one", "read", False, "allow"),
        ("example/one", "push", True, "ask"),
        ("example/one", "push", False, "ask"),
        ("example/one", "pull_request", False, None),
        ("example/two", "read", False, "allow"),
        ("example/two", "push", False, "deny"),
        ("example/two", "push", True, None),
        ("example/unregistered", "read", False, "deny"),
    ],
)
def test_repository_access_resolves_by_operation(
    repository: str,
    operation: RepositoryOperation,
    session_branch: bool,
    expected: Decision | None,
) -> None:
    assert (
        RepositoryPolicy.resolve(
            repository,
            operation,
            session_branch=session_branch,
            repositories=_REPOS,
            policies=(
                RepositoryPolicy.parse(_OVERRIDE, _REPOS),
                RepositoryPolicy.parse(_ENVIRONMENT, _REPOS),
            ),
        )
        == expected
    )
