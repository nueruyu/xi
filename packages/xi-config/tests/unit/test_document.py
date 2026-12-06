import tomllib

import pytest
from xi_config import TomlEdit, edit_toml


def test_edit_preserves_comments_and_dotted_keys() -> None:
    original = (
        '# configuration\n[repositories."owner/project"]\n'
        'push.session_branch = "ask" # approval\nread = "allow"\n'
    )
    updated = edit_toml(
        original,
        [
            TomlEdit(
                "set",
                ("repositories", "owner/project", "push", "session_branch"),
                "deny",
            ),
            TomlEdit("remove", ("repositories", "owner/project", "read")),
        ],
    )
    assert "# configuration" in updated
    assert 'push.session_branch = "deny" # approval' in updated
    assert tomllib.loads(updated) == {
        "repositories": {"owner/project": {"push": {"session_branch": "deny"}}}
    }


def test_add_remove_and_empty_edits() -> None:
    assert edit_toml("# comment\n", []) == "# comment\n"
    updated = edit_toml(
        "# comment\n",
        [TomlEdit("set", ("network", "allowed_https_hosts", "inherit"), False)],
    )
    assert tomllib.loads(updated) == {
        "network": {"allowed_https_hosts": {"inherit": False}}
    }
    assert tomllib.loads(edit_toml(updated, [TomlEdit("remove", ("network",))])) == {}


@pytest.mark.parametrize(
    "edit",
    [
        TomlEdit("set", (), True),
        TomlEdit("set", ("x",)),
        TomlEdit("remove", ("x",), True),
        TomlEdit("set", ("x", "y"), True),
    ],
)
def test_invalid_edit(edit: TomlEdit) -> None:
    with pytest.raises(ValueError):
        edit_toml("x = 1\n", [edit])
