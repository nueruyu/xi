from pathlib import PurePosixPath

from xi_sandbox.environment import Environment

from ._context_patch import unified_update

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
    + r"""LC_ALL=C awk -v start="$2" -v count="$3" '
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
} | LC_ALL=C awk -v limit="$4" '
    function excerpt(line, column,    start, end) {
        if (length(line) <= 2000) return line
        start = column > 512 ? column - 120 : 1
        end = start + 2000
        # Use byte offsets from Git, and keep UTF-8 characters intact.
        while (substr(line, start, 1) ~ /[\200-\277]/) start++
        while (substr(line, end, 1) ~ /[\200-\277]/) end--
        return (start > 1 ? "[...] " : "") substr(line, start, end - start) \
            (end <= length(line) ? " [line truncated]" : "")
    }
    # Git puts each quoted filename on its own line and a blank line between files.
    /^$/ { path = ""; next }
    path == "" { path = $0; next }
    count >= limit || bytes >= 32000 {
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
} | LC_ALL=C awk -v offset="$2" -v limit="$3" '
    FILENAME != "-" { deleted[$0] = 1; next }
    $0 in deleted { next }
    ++seen <= offset { next }
    count >= limit || bytes + length($0) > 32000 {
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
budget=24000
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
        take=8192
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
    if patch.startswith("*** Begin Patch"):

        async def read(path: str) -> str:
            result = await env.execute(
                ["sh", "-c", _REGULAR_FILE + 'cat "./$path"', "xi-patch", _path(path)],
                cwd=root,
            )
            if result.exit_code:
                raise ValueError(result.stderr.decode(errors="replace").strip())
            return result.stdout.decode("utf-8")

        patch = await unified_update(patch, read)
        if len(patch.encode()) > 96 * 1024:
            raise ValueError(
                "Generated diff exceeds 96 KiB. Split the edit into smaller patches."
            )
    # Git requires the patch record terminator even when the file itself has no final newline.
    await _run(env, root, _APPLY, patch if patch.endswith("\n") else patch + "\n")
    return "Applied patch to the working tree."


async def list_files(
    env: Environment, root: str, pattern: str, offset: int, limit: int
) -> str:
    if len(pattern.encode()) > 1024 or "\n" in pattern:
        raise ValueError("Use a repository-relative glob of up to 1024 bytes.")
    if not 0 <= offset <= 2**31 - 1 or not 1 <= limit <= 200:
        raise ValueError(
            "Use a nonnegative offset and request between 1 and 200 paths."
        )
    return await _run(env, root, _LIST, _path(pattern), str(offset), str(limit))


async def project_instructions(env: Environment, root: str, directory: str) -> str:
    if len(directory.encode()) > 4095:
        raise ValueError("Directory path is too long.")
    return (
        await _run(env, root, _GUIDANCE, _path(directory, allow_root=True))
    ).removeprefix("\n")
