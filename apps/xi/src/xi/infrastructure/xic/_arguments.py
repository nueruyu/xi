import argparse
from typing import NoReturn

from ...application.history import DEFAULT_HISTORY_PAGE_ITEMS
from ...application.tool_execution import MAX_OUTPUT_READ_BYTES
from .._workspace_limits import MAX_SOURCE_READ_LINES

_DEFAULT_LIST_LIMIT = 80
_DEFAULT_SEARCH_MATCHES = 40


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ValueError(f"{self.prog}: {message}")


def parsers() -> dict[str, _Parser]:
    commands: dict[str, _Parser] = {}

    def command(name: str, description: str, *, repository: bool = True) -> _Parser:
        parser = _Parser(
            prog="xic " + name,
            description=description,
            add_help=False,
            allow_abbrev=False,
        )
        if repository:
            parser.add_argument(
                "--repo",
                help="registered owner/name (defaults to the shell repository)",
            )
        commands[name] = parser
        return parser

    ls = command(
        "list", "List tracked and non-ignored paths matching a root-relative glob."
    )
    ls.add_argument("pattern", nargs="?", default="**/*")
    ls.add_argument("--offset", type=int, default=0)
    ls.add_argument("--limit", type=int, default=_DEFAULT_LIST_LIMIT)
    read = command("read", "Read numbered lines from a repository-relative path.")
    read.add_argument("path")
    read.add_argument("--start-line", type=int, default=1)
    read.add_argument("--line-count", type=int, default=MAX_SOURCE_READ_LINES)
    search = command("search", "Search repository files for matching lines.")
    search.add_argument("query")
    search.add_argument("path", nargs="?", default=".")
    search.add_argument("--regex", action="store_true")
    search.add_argument("--max-matches", type=int, default=_DEFAULT_SEARCH_MATCHES)
    command("project-instructions", "Read applicable AGENTS.md files.").add_argument(
        "directory", nargs="?", default="."
    )
    command("apply-patch", "Apply a unified diff or a Begin Patch update from stdin.")
    command(
        "commit", "Commit the complete working tree on the session branch."
    ).add_argument("message")
    command("push", "Request publication of the session branch.")
    pr = command(
        "create-pull-request", "Request publication of the session pull request."
    )
    pr.add_argument("title")
    pr.add_argument("--body", default="")
    command(
        "web-search", "Search allowed public websites.", repository=False
    ).add_argument("query")
    fetch = command("web-fetch", "Read a permitted HTTPS page.", repository=False)
    fetch.add_argument("url")
    fetch.add_argument("--offset", type=int, default=0)
    for name, description in (
        ("output-read", "Read a bounded byte range of saved shell output."),
        ("output-tail", "Read the last bytes of saved shell output."),
        ("output-search", "Find literal text in saved shell output."),
    ):
        output = command(name, description, repository=False)
        output.add_argument("execution_id")
        output.add_argument("--stream", choices=("stdout", "stderr"), default="stdout")
        if name != "output-tail":
            output.add_argument("--offset", type=int, default=0)
        if name == "output-search":
            output.add_argument("query")
        else:
            output.add_argument("--limit", type=int, default=MAX_OUTPUT_READ_BYTES)
            output.add_argument("--base64", action="store_true")
    history_read = command(
        "history-read", "Read paginated original history for a run.", repository=False
    )
    history_read.add_argument("--run", required=True, help="run ID in this session")
    history_search = command(
        "history-search",
        "Find case-sensitive literal text in session history and saved shell output.",
        repository=False,
    )
    history_search.add_argument("query")
    history_search.add_argument("--run", help="restrict to a run in this session")
    history_search.add_argument("--tool", help="restrict to a tool name")
    history_search.add_argument("--kind", help="restrict to a history record kind")
    for history in (history_read, history_search):
        history.add_argument("--cursor", help="continue from a returned cursor")
        history.add_argument("--limit", type=int, default=DEFAULT_HISTORY_PAGE_ITEMS)
    return commands
