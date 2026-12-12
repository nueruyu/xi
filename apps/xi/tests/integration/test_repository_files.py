import asyncio
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from xi.domain.environment import RepositorySource
from xi.infrastructure.workbench import GitWorkspace
from xi.infrastructure.workbench._repositories import PreparedRepository
from xi_sandbox import CommandResult, Sandbox

_SLUG = "example/one"
_PATCH = """--- a/tracked.txt
+++ b/tracked.txt
@@ -1 +1 @@
-original
+updated
"""


@pytest.fixture
def workspace(repo: Path) -> GitWorkspace:
    async def execute(argv: Sequence[str], *, cwd: str) -> CommandResult:
        assert cwd == str(repo)
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        assert process.returncode is not None
        return CommandResult(process.returncode, stdout, stderr)

    env = MagicMock(spec=Sandbox)
    env.execute.side_effect = execute
    source = RepositorySource(_SLUG)
    prepared = PreparedRepository(source, repo, "a" * 40, "main", "xi/test", str(repo))
    return GitWorkspace(env, {_SLUG: prepared})


async def test_numbered_read_handles_unusual_paths_and_paginates(
    workspace: GitWorkspace, repo: Path
) -> None:
    path = "a=b somewhere [1].txt"
    (repo / path).write_text("first\n\nthird\nlast")
    assert (
        await workspace.read_file(_SLUG, path, 2, 2)
        == "2\t\n3\tthird\n[Continue at line 4]"
    )
    assert await workspace.read_file(_SLUG, path, 4, 2) == "4\tlast"
    assert await workspace.read_file(_SLUG, path, 5, 2) == "[End of file: 4 lines]"
    (repo / path).write_text("x" * 9999)
    assert (await workspace.read_file(_SLUG, path, 1, 1)).endswith(" [line truncated]")
    (repo / path).write_bytes(b"binary\x00data")
    with pytest.raises(ValueError, match="Binary"):
        await workspace.read_file(_SLUG, path, 1, 1)


async def test_read_returns_contiguous_pages_within_shell_limit(
    workspace: GitWorkspace, repo: Path
) -> None:
    path = "many.txt"
    (repo / path).write_text("short code\n" * 400)
    page = await workspace.read_file(_SLUG, path, 1, 400)
    assert len(page.splitlines()) == 400
    assert page.endswith("400\tshort code")
    (repo / path).write_text(("long line " + "日" * 30 + "\n") * 400)
    first = await workspace.read_file(_SLUG, path, 1, 400)
    lines = first.split("\n")
    next_line = len(lines)
    assert lines[-1] == f"[Continue at line {next_line}]"
    assert [int(line.split("\t", 1)[0]) for line in lines[:-1]] == list(
        range(1, next_line)
    )
    assert len(json.dumps(first + "\n")) <= 16 * 1024
    second = await workspace.read_file(_SLUG, path, next_line, 400)
    assert second.startswith(f"{next_line}\t")


async def test_file_selection_and_limits(workspace: GitWorkspace, repo: Path) -> None:
    for path in ("/tmp/test", "../other/test", ".git/config", "", "."):
        with pytest.raises(ValueError, match="relative"):
            await workspace.read_file(_SLUG, path, 1, 10)
    (repo / "linked").symlink_to(repo, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        await workspace.read_file(_SLUG, "linked/tracked.txt", 1, 10)
    with pytest.raises(ValueError, match="not found"):
        await workspace.read_file(_SLUG, "absent", 1, 10)
    with pytest.raises(ValueError, match="start line"):
        await workspace.read_file(_SLUG, "tracked.txt", 0, 10)
    with pytest.raises(ValueError, match="registered"):
        await workspace.apply_patch("example/other", _PATCH)


async def test_searches_working_tree_with_an_explicit_result_limit(
    workspace: GitWorkspace, repo: Path
) -> None:
    (repo / "tracked.txt").write_text("a.b\naxb\n")
    (repo / "extra").mkdir()
    (repo / "extra" / "new [1]").write_text("a.b\n" * 4)
    (repo / ".gitignore").write_text("ignored\n")
    (repo / "ignored").write_text("a.b")
    (repo / "binary").write_bytes(b"a.b\x00")
    literal = await workspace.search_files(_SLUG, "a.b", ".", False, 20)
    assert len(literal.splitlines()) == 5
    assert "tracked.txt:1:a.b" in literal and "extra/new [1]:4:a.b" in literal
    assert await workspace.search_files(_SLUG, "^a.b$", "tracked.txt", True, 2) == (
        "tracked.txt:1:a.b\ntracked.txt:2:axb"
    )
    limited = await workspace.search_files(_SLUG, "a.b", "extra/new [1]", False, 1)
    assert limited == "extra/new [1]:1:a.b\n[More matches: narrow the query or path.]"
    assert (
        await workspace.search_files(_SLUG, "missing", ".", False, 5) == "[No matches]"
    )
    with pytest.raises(ValueError):
        await workspace.search_files(_SLUG, "[", ".", True, 5)


async def test_search_excerpt_keeps_the_first_match_and_utf8_boundaries(
    workspace: GitWorkspace, repo: Path
) -> None:
    path = "\u8cc7\u6599:2:3.md"
    word = "\u6c7a\u5b9a"
    long_line = "\u754c" * 1700 + word + "\u754c" * 1000
    (repo / path).write_text(long_line + "\n" + word)
    for query, regex in ((word, False), (word[0] + ".", True)):
        result = await workspace.search_files(_SLUG, query, ".", regex, 5)
        first, second = result.splitlines()
        assert first.startswith(f"{path}:1:[...] ") and first.endswith(
            " [line truncated]"
        )
        assert word in first and "\ufffd" not in first and len(first.encode()) < 2100
        assert second == f"{path}:2:{word}"

    unusual = 'two\nlines"\\.md'
    (repo / unusual).write_text(word)
    assert await workspace.search_files(_SLUG, word, unusual, False, 1) == (
        r'"two\nlines\"\\.md":1:' + word
    )


async def test_applies_context_patch_without_staging_or_partially_applying(
    workspace: GitWorkspace, repo: Path
) -> None:
    index = (repo / ".git/index").read_bytes()
    assert (
        await workspace.apply_patch(_SLUG, _PATCH)
        == "Applied patch to the working tree."
    )
    original = (repo / "tracked.txt").read_bytes()
    assert original == b"updated\n"
    with pytest.raises(ValueError, match="patch"):
        await workspace.apply_patch(_SLUG, _PATCH)
    with pytest.raises(ValueError):
        await workspace.apply_patch(
            _SLUG,
            _PATCH.replace("-original", "-updated").replace("+updated", "+changed")
            + _PATCH.replace("tracked.txt", "missing"),
        )
    assert (repo / "tracked.txt").read_bytes() == original
    assert (repo / ".git/index").read_bytes() == index


@pytest.mark.parametrize(
    "marker, expected",
    [("", b"updated\n"), ("\n\\ No newline at end of file", b"updated")],
)
async def test_patch_string_may_end_at_its_last_record(
    workspace: GitWorkspace, repo: Path, marker: str, expected: bytes
) -> None:
    index = (repo / ".git/index").read_bytes()
    await workspace.apply_patch(_SLUG, _PATCH.rstrip("\n") + marker)
    assert (repo / "tracked.txt").read_bytes() == expected
    assert (repo / ".git/index").read_bytes() == index


async def test_lists_paths_with_stable_pages_and_git_globs(
    workspace: GitWorkspace, repo: Path
) -> None:
    (repo / "pkg").mkdir()
    (repo / "root.py").write_text("")
    (repo / "pkg" / "extra 1.py").write_text("")
    (repo / "pkg" / "tracked.py").write_text("")
    (repo / "ignored.py").write_text("")
    (repo / ".gitignore").write_text("ignored.py\n")
    subprocess.run(["git", "add", "pkg/tracked.py"], cwd=repo, check=True)
    (repo / "pkg" / "deleted.py").write_text("")
    subprocess.run(["git", "add", "pkg/deleted.py"], cwd=repo, check=True)
    (repo / "pkg" / "deleted.py").unlink()
    found = await workspace.list_files(_SLUG, "**/*.py", 0, 20)
    assert set(found.splitlines()) == {"root.py", "pkg/extra 1.py", "pkg/tracked.py"}
    first = await workspace.list_files(_SLUG, "**/*.py", 0, 2)
    assert first.splitlines() == [
        *found.splitlines()[:2],
        "[More files: continue with offset 2]",
    ]
    assert await workspace.list_files(_SLUG, "**/*.py", 2, 2) == found.splitlines()[2]
    assert await workspace.list_files(_SLUG, "*.py", 0, 20) == "root.py"
    assert (
        await workspace.list_files(_SLUG, "**/*.py", 3, 20) == "[No files on this page]"
    )
    for invalid in ("../*", "/src/*", ".git/objects/*"):
        with pytest.raises(ValueError, match="relative"):
            await workspace.list_files(_SLUG, invalid, 0, 1)


async def test_reads_only_applicable_guidance_for_existing_and_new_directories(
    workspace: GitWorkspace, repo: Path
) -> None:
    assert (
        await workspace.project_instructions(_SLUG, ".")
        == "[No applicable AGENTS.md files]"
    )
    (repo / "AGENTS.md").write_text("Top-level convention.\n")
    for name in ("a b", "sibling"):
        (repo / name).mkdir()
        (repo / name / "AGENTS.md").write_text(f"Guidance for {name}.")
    assert await workspace.project_instructions(_SLUG, "a b/new/future") == (
        "[AGENTS.md]\nTop-level convention.\n\n\n[a b/AGENTS.md]\nGuidance for a b."
    )
    with pytest.raises(ValueError, match="containing directory"):
        await workspace.project_instructions(_SLUG, "AGENTS.md")
    (repo / "a b" / "AGENTS.md").unlink()
    (repo / "a b" / "AGENTS.md").symlink_to(repo / "sibling" / "AGENTS.md")
    guidance = await workspace.project_instructions(_SLUG, "a b")
    assert "Top-level convention" in guidance and "Skipped symbolic link" in guidance
    assert "Guidance for sibling" not in guidance
    (repo / "alias").symlink_to(repo / "sibling", target_is_directory=True)
    with pytest.raises(ValueError, match="symbolic link"):
        await workspace.project_instructions(_SLUG, "alias/deeper")
    (repo / "AGENTS.md").write_text("x" * 50000)
    shortened = await workspace.project_instructions(_SLUG, "sibling")
    assert (
        len(shortened) < 8500
        and "Excerpt limited" in shortened
        and "Guidance for sibling." in shortened
    )


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
async def test_begin_patch_updates_multiple_hunks_and_preserves_line_endings(
    workspace: GitWorkspace, repo: Path, newline: str
) -> None:
    path = repo / "with space.txt"
    path.write_bytes(newline.join(["alpha", "beta", "middle", "omega"]).encode())
    patch = """*** Begin Patch
*** Update File: with space.txt
@@
 alpha
+insert
 beta
@@
-omega
+end
*** End Patch"""
    await workspace.apply_patch(_SLUG, patch)
    assert (
        path.read_bytes()
        == newline.join(["alpha", "insert", "beta", "middle", "end"]).encode()
    )


async def test_ambiguous_context_keeps_all_files_untouched(
    workspace: GitWorkspace, repo: Path
) -> None:
    (repo / "twice.txt").write_text("same\nsame\n")
    with pytest.raises(ValueError, match="ambiguous"):
        await workspace.apply_patch(
            _SLUG,
            """*** Begin Patch
*** Update File: tracked.txt
@@
-original
+edited
*** Update File: twice.txt
@@
-same
+replacement
*** End Patch""",
        )
    assert (repo / "tracked.txt").read_text() == "original\n"
    assert (repo / "twice.txt").read_text() == "same\nsame\n"
