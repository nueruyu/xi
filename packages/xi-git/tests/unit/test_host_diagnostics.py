import sys

import pytest
from xi_git._host import _host_command
from xi_git.exceptions import GitCommandError

_SECRET = "do-not-expose-test-token"


@pytest.mark.parametrize(
    ("stderr", "reason"),
    [
        (
            f"fatal: Authentication failed for 'https://user:{_SECRET}@example.test/'",
            "The remote rejected Git authentication.",
        ),
        (
            f"error: The requested URL returned error: 403 ({_SECRET})",
            "The remote returned HTTP 403.",
        ),
        (f"unrecognized error: {_SECRET}", "Git did not report a recognized reason."),
    ],
)
async def test_git_diagnostic_does_not_expose_raw_output(
    stderr: str, reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(GitCommandError) as caught:
        await _host_command(
            sys.executable,
            "-c",
            "import sys; print(sys.argv[1]); print(sys.argv[2], file=sys.stderr); "
            "sys.exit(1)",
            _SECRET,
            stderr,
            git_operation="Push GitHub branch",
        )

    assert caught.value.operation == "Push GitHub branch"
    assert caught.value.exit_code == 1
    assert caught.value.reason == reason
    assert reason in caplog.text
    assert _SECRET not in str(caught.value)
    assert _SECRET not in caplog.text
