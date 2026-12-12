import json
from pathlib import PurePosixPath

from xi_sandbox import Sandbox

from .._workspace_limits import (
    MAX_PATCH_BYTES,
    MAX_PATCH_KIB,
    MAX_SHELL_OUTPUT_BYTES,
    MAX_SOURCE_READ_LINES,
)
from ._context_patch import BEGIN_PATCH, unified_update

_MAX_LINE_OR_OFFSET = 2**31 - 1
_MAX_SEARCH_QUERY_BYTES = 4096
_MAX_SEARCH_MATCHES = 100
_MAX_GLOB_BYTES = 1024
_MAX_LIST_PATHS = 200
_MAX_GUIDANCE_PATH_BYTES = 4095
_RESULT_BYTE_BUDGET = 32_000
_MAX_LINE_BYTES = 2000
_GUIDANCE_FILE_BYTES = 8192
_GUIDANCE_TOTAL_BYTES = 24_000

# Check each component in the guest before opening a regular file. Prefixing the
# name with ./ also keeps awk from interpreting '-' or 'a=b' as an operand.
_REGULAR_FILE = r"""set -eu
path=$1
part=$path
while :; do
    if [ -L "./$part" ]; then echo 'Choose a regular file, not a symlink.' >&2; exit 2; fi
    case "$part" in */*) part=${part%/*} ;; *) break ;; esac
done
if [ ! -f "./$path" ]; then echo 'Regular file not found.' >&2; exit 2; fi
"""

_READ = (
    _REGULAR_FILE
    + r"""LC_ALL=C awk -v start="$2" -v count="$3" -v budget="$4" -v line_limit="$5" '
    BEGIN { line_prefix_bytes = 12 }
    NR < start { next }
    NR >= start + count || bytes >= budget { print "[Continue at line " NR "]"; exit }
    index($0, sprintf("%c", 0)) { print "Binary file." > "/dev/stderr"; exit 2 }
    {
        line = length($0) > line_limit ? substr($0, 1, line_limit) " [line truncated]" : $0
        print NR "\t" line
        bytes += length(line) + line_prefix_bytes
    }
    END { if (NR < start) print "[End of file: " NR " lines]" }
' "./$path"
"""
)

# Keep the return code of git grep separate from its data. awk drains the pipe,
# retaining only a bounded excerpt, so a broad match cannot fill the tool result.
_SEARCH = r"""set -eu
status=$(mktemp)
trap 'rm -f -- "$status"' EXIT
{
    code=0
    git -c core.quotePath=false --literal-pathspecs grep --no-color --heading --break --column \
        --full-name -n -I --untracked --no-textconv "$3" -e "$1" -- "$2" || code=$?
    printf '%s\n' "$code" > "$status"
} | LC_ALL=C awk -v limit="$4" -v budget="$5" -v line_limit="$6" '
    BEGIN { excerpt_shift_column = 512; leading_context_bytes = 120 }
    function excerpt(line, column,    start, end) {
        if (length(line) <= line_limit) return line
        start = column > excerpt_shift_column ? column - leading_context_bytes : 1
        end = start + line_limit
        # Use byte offsets from Git, and keep UTF-8 characters intact.
        while (substr(line, start, 1) ~ /[\200-\277]/) start++
        while (substr(line, end, 1) ~ /[\200-\277]/) end--
        return (start > 1 ? "[...] " : "") substr(line, start, end - start) \
            (end <= length(line) ? " [line truncated]" : "")
    }
    # Git puts each quoted filename on its own line and a blank line between files.
    /^$/ { path = ""; next }
    path == "" { path = $0; next }
    count >= limit || bytes >= budget {
        if (!more++) print "[More matches: narrow the query or path.]"
        next
    }
    {
        number_end = index($0, ":")
        rest = substr($0, number_end + 1)
        column_end = index(rest, ":")
        line = path ":" substr($0, 1, number_end) \
            excerpt(substr(rest, column_end + 1), substr(rest, 1, column_end - 1) + 0)
        print line
        bytes += length(line) + 1
        count++
    }
'
case "$(cat "$status")" in 0) ;; 1) printf '%s\n' '[No matches]' ;; *) exit 2 ;; esac
"""

_LIST = r"""set -eu
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
git -c core.quotePath=false ls-files --deleted -- ":(top,glob)$1" > "$dir/deleted"
{
    code=0
    git -c core.quotePath=false ls-files --cached --others --exclude-standard --deduplicate -- ":(top,glob)$1" || code=$?
    printf '%s\n' "$code" > "$dir/status"
} | LC_ALL=C awk -v offset="$2" -v limit="$3" -v budget="$4" '
    FILENAME != "-" { deleted[$0] = 1; next }
    $0 in deleted { next }
    ++seen <= offset { next }
    count >= limit || bytes + length($0) > budget {
        if (!more++) print "[More files: continue with offset " (offset + count) "]"
        next
    }
    !more { print; count++; bytes += length($0) + 1 }
    END { if (seen <= offset) print "[No files on this page]" }
' "$dir/deleted" -
test "$(cat "$dir/status")" = 0
"""

_GUIDANCE = r"""set -eu
dir=.
rest=$1
found=0
budget=$2
file_budget=$3
while :; do
    file=${dir#./}/AGENTS.md
    if [ "$dir" = . ]; then file=AGENTS.md; fi
    if [ -L "./$file" ]; then
        found=1
        printf '[Skipped symbolic link: %s]\n' "$file"
    elif [ -f "./$file" ]; then
        found=1
        printf '\n[%s]\n' "$file"
        size=$(wc -c < "./$file")
        take=$file_budget
        if [ "$budget" -lt "$take" ]; then take=$budget; fi
        if [ "$size" -lt "$take" ]; then take=$size; fi
        head -c "$take" "./$file"
        printf '\n'
        budget=$((budget - take))
        if [ "$size" -gt "$take" ]; then printf '[Excerpt limited; use read_file on %s for the rest.]\n' "$file"; fi
    fi
    case "$rest" in .|'') break ;; */*) part=${rest%%/*}; rest=${rest#*/} ;; *) part=$rest; rest='' ;; esac
    dir="$dir/$part"
    if [ -L "$dir" ]; then printf 'Choose a directory inside the repository, not a symbolic link.\n' >&2; exit 2; fi
    if [ ! -e "$dir" ]; then break; fi
    if [ ! -d "$dir" ]; then printf 'Choose the containing directory of the file.\n' >&2; exit 2; fi
done
if [ "$found" = 0 ]; then printf '[No applicable AGENTS.md files]\n'; fi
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


async def _run(env: Sandbox, root: str, script: str, *args: str) -> str:
    result = await env.execute(["sh", "-c", script, "xi-files", *args], cwd=root)
    if result.exit_code:
        raise ValueError(
            result.stderr.decode(errors="replace").strip() or "File operation failed."
        )
    return result.stdout.decode(errors="replace").removesuffix("\n")


def _bounded_read_page(text: str, start_line: int) -> str:
    if len(json.dumps(text + "\n")) <= MAX_SHELL_OUTPUT_BYTES:
        return text
    lines: list[str] = []
    size = len(json.dumps(""))
    for line in text.split("\n"):
        # Reserve the bridge newline and the continuation marker after this line.
        continuation = f"[Continue at line {start_line + len(lines) + 1}]"
        line_size = len(json.dumps(line + "\n")) - 2
        if (
            size + line_size + len(json.dumps(continuation + "\n")) - 2
            > MAX_SHELL_OUTPUT_BYTES
        ):
            break
        lines.append(line)
        size += line_size
    lines.append(f"[Continue at line {start_line + len(lines)}]")
    return "\n".join(lines)


async def read_file(
    env: Sandbox, root: str, path: str, start_line: int, line_count: int
) -> str:
    if (
        not 1 <= start_line <= _MAX_LINE_OR_OFFSET
        or not 1 <= line_count <= MAX_SOURCE_READ_LINES
    ):
        raise ValueError(
            f"Use a positive start line and request 1 to {MAX_SOURCE_READ_LINES} lines."
        )
    text = await _run(
        env,
        root,
        _READ,
        _path(path),
        str(start_line),
        str(line_count),
        str(_RESULT_BYTE_BUDGET),
        str(_MAX_LINE_BYTES),
    )
    return _bounded_read_page(text, start_line)


async def search_files(
    env: Sandbox, root: str, query: str, path: str, regex: bool, max_matches: int
) -> str:
    if (
        not query
        or any(ch in query for ch in ("\n", "\0"))
        or len(query.encode()) > _MAX_SEARCH_QUERY_BYTES
    ):
        raise ValueError(
            f"Search for a single nonempty pattern of up to {_MAX_SEARCH_QUERY_BYTES} bytes."
        )
    if not 1 <= max_matches <= _MAX_SEARCH_MATCHES:
        raise ValueError(f"Request between 1 and {_MAX_SEARCH_MATCHES} matches.")
    return await _run(
        env,
        root,
        _SEARCH,
        query,
        _path(path, allow_root=True),
        "-E" if regex else "-F",
        str(max_matches),
        str(_RESULT_BYTE_BUDGET),
        str(_MAX_LINE_BYTES),
    )


async def apply_patch(env: Sandbox, root: str, patch: str) -> str:
    if not patch.strip() or "\x00" in patch or len(patch.encode()) > MAX_PATCH_BYTES:
        raise ValueError(f"Provide a unified text diff of up to {MAX_PATCH_KIB} KiB.")
    if patch.startswith(BEGIN_PATCH):

        async def read(path: str) -> str:
            result = await env.execute(
                ["sh", "-c", _REGULAR_FILE + 'cat "./$path"', "xi-patch", _path(path)],
                cwd=root,
            )
            if result.exit_code:
                raise ValueError(result.stderr.decode(errors="replace").strip())
            return result.stdout.decode("utf-8")

        patch = await unified_update(patch, read)
        if len(patch.encode()) > MAX_PATCH_BYTES:
            raise ValueError(
                f"Generated diff exceeds {MAX_PATCH_KIB} KiB. Split the edit into smaller patches."
            )
    # Git requires the patch record terminator even when the file itself has no final newline.
    await _run(env, root, _APPLY, patch if patch.endswith("\n") else patch + "\n")
    return "Applied patch to the working tree."


async def list_files(
    env: Sandbox, root: str, pattern: str, offset: int, limit: int
) -> str:
    if len(pattern.encode()) > _MAX_GLOB_BYTES or "\n" in pattern:
        raise ValueError(
            f"Use a repository-relative glob of up to {_MAX_GLOB_BYTES} bytes."
        )
    if not 0 <= offset <= _MAX_LINE_OR_OFFSET or not 1 <= limit <= _MAX_LIST_PATHS:
        raise ValueError(
            f"Use a nonnegative offset and request between 1 and {_MAX_LIST_PATHS} paths."
        )
    return await _run(
        env,
        root,
        _LIST,
        _path(pattern),
        str(offset),
        str(limit),
        str(_RESULT_BYTE_BUDGET),
    )


async def project_instructions(env: Sandbox, root: str, directory: str) -> str:
    if len(directory.encode()) > _MAX_GUIDANCE_PATH_BYTES:
        raise ValueError("Directory path is too long.")
    return (
        await _run(
            env,
            root,
            _GUIDANCE,
            _path(directory, allow_root=True),
            str(_GUIDANCE_TOTAL_BYTES),
            str(_GUIDANCE_FILE_BYTES),
        )
    ).removeprefix("\n")
