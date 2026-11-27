from pathlib import PurePosixPath

from ...environment import Environment

# Check each component in the guest before opening a regular file. Prefixing the
# name with ./ also keeps awk from interpreting '-' or 'a=b' as an operand.
_READ = r"""set -eu
path=$1
part=$path
while :; do
    if [ -L "./$part" ]; then echo 'Choose a regular file, not a symlink.' >&2; exit 2; fi
    case "$part" in */*) part=${part%/*} ;; *) break ;; esac
done
if [ ! -f "./$path" ]; then echo 'Regular file not found.' >&2; exit 2; fi
LC_ALL=C awk -v start="$2" -v count="$3" '
    NR < start { next }
    NR >= start + count || bytes >= 32000 { print "[Continue at line " NR "]"; exit }
    index($0, sprintf("%c", 0)) { print "Binary file." > "/dev/stderr"; exit 2 }
    {
        line = length($0) > 2000 ? substr($0, 1, 2000) " [line truncated]" : $0
        print NR "\t" line
        bytes += length(line) + 12
    }
    END { if (NR < start) print "[End of file: " NR " lines]" }
' "./$path"
"""

# Keep the return code of git grep separate from its data. awk drains the pipe,
# retaining only a bounded excerpt, so a broad match cannot fill the tool result.
_SEARCH = r"""set -eu
status=$(mktemp)
trap 'rm -f -- "$status"' EXIT
{
    code=0
    git --literal-pathspecs grep --no-color --no-heading --no-break --no-column \
        --full-name -n -I --untracked --no-textconv "$3" -e "$1" -- "$2" || code=$?
    printf '%s\n' "$code" > "$status"
} | LC_ALL=C awk -v limit="$4" '
    count >= limit || bytes >= 32000 {
        if (!more++) print "[More matches: narrow the query or path.]"
        next
    }
    {
        line = length($0) > 2000 ? substr($0, 1, 2000) " [line truncated]" : $0
        print line
        bytes += length(line) + 1
        count++
    }
'
case "$(cat "$status")" in 0) ;; 1) printf '%s\n' '[No matches]' ;; *) exit 2 ;; esac
"""

_APPLY = """printf '%s' "$1" | git apply --whitespace=nowarn -"""


def _path(value: str, *, allow_root: bool = False) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or "\x00" in value
        or path.is_absolute()
        or ".." in path.parts
        or ".git" in path.parts
        or (not path.parts and not allow_root)
    ):
        raise ValueError("Choose a path relative to the selected repository.")
    return str(path)


async def _run(env: Environment, root: str, script: str, *args: str) -> str:
    result = await env.execute(["sh", "-c", script, "xi-files", *args], cwd=root)
    if result.exit_code:
        raise ValueError(
            result.stderr.decode(errors="replace").strip() or "File operation failed."
        )
    return result.stdout.decode(errors="replace").removesuffix("\n")


async def read_file(
    env: Environment, root: str, path: str, start_line: int, line_count: int
) -> str:
    if not 1 <= start_line <= 2**31 - 1 or not 1 <= line_count <= 200:
        raise ValueError("Use a positive start line and request 1 to 200 lines.")
    return await _run(env, root, _READ, _path(path), str(start_line), str(line_count))


async def search_files(
    env: Environment, root: str, query: str, path: str, regex: bool, max_matches: int
) -> str:
    if (
        not query
        or any(ch in query for ch in ("\n", "\0"))
        or len(query.encode()) > 4096
    ):
        raise ValueError("Search for a single nonempty pattern of up to 4096 bytes.")
    if not 1 <= max_matches <= 100:
        raise ValueError("Request between 1 and 100 matches.")
    return await _run(
        env,
        root,
        _SEARCH,
        query,
        _path(path, allow_root=True),
        "-E" if regex else "-F",
        str(max_matches),
    )


async def apply_patch(env: Environment, root: str, patch: str) -> str:
    if not patch.strip() or "\x00" in patch or len(patch.encode()) > 96 * 1024:
        raise ValueError("Provide a unified text diff of up to 96 KiB.")
    await _run(env, root, _APPLY, patch)
    return "Applied patch to the working tree."
