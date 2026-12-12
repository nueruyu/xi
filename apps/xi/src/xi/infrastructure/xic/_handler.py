import argparse
import asyncio
import base64
import json
from bisect import bisect_right
from dataclasses import asdict, dataclass, field
from http import HTTPStatus

import aiohttp
from xi_git.exceptions import GitCommandError
from xi_sandbox.guest_bridge import Reply, Request

from ...application.history import HistoryPage, ReadRunHistory, SearchHistory
from ...application.publication import PublishChanges
from ...application.tool_execution import OutputPage, ReadToolOutput, SearchToolOutput
from ...application.workspace import (
    ApplyWorkspacePatch,
    CommitChanges,
    ListWorkspaceFiles,
    ReadProjectInstructions,
    ReadWorkspaceFile,
    SearchWorkspaceFiles,
)
from ...domain.environment_config import WebResearchPolicy
from ...domain.run import RunId
from .._workspace_limits import MAX_PATCH_BYTES, MAX_PATCH_KIB, MAX_SHELL_OUTPUT_BYTES
from ..web_research import read_public_page, search_public_pages
from ..web_research.exceptions import SearchUnavailable
from ._arguments import parsers
from ._protocol import MAX_XIC_REQUEST_BYTES, XIC_REQUEST_PATH

_COMMANDS = parsers()
_MAX_ARG_COUNT_DIGITS = 6
_MAX_ARG_LENGTH_HEADER_BYTES = 8
_WEB_PAGE_CHARS = 16_000
# Fit within the shell tool's escaped stdout excerpt, including its final newline.
_HISTORY_RESPONSE_BYTES = 3800


def _decode_call(data: bytes) -> tuple[list[str], str]:
    try:
        count, body = data.split(b"\n", 1)
        if not count.isdigit() or len(count) > _MAX_ARG_COUNT_DIGITS:
            raise ValueError
        offset = 0
        args: list[str] = []
        for _ in range(int(count)):
            end = body.index(b":", offset, offset + _MAX_ARG_LENGTH_HEADER_BYTES)
            length = body[offset:end]
            if not length.isdigit():
                raise ValueError
            offset = end + 1 + int(length)
            if offset > len(body):
                raise ValueError
            args.append(body[end + 1 : offset].decode())
        if len(body) - offset > MAX_PATCH_BYTES:
            raise ValueError(f"patch exceeds {MAX_PATCH_KIB} KiB")
        return args, body[offset:].decode()
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"Invalid xic arguments: {error}") from None


def _history_json(page: HistoryPage) -> str:
    entries: list[dict[str, object]] = [
        {key: value for key, value in asdict(entry).items() if value is not None}
        for entry in page.entries
    ]
    next_cursor = page.next_cursor
    while True:
        result = json.dumps(
            {
                "next_cursor": next_cursor,
                "entries": entries,
                "unavailable_outputs": page.unavailable_outputs,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(json.dumps(result + "\n")) <= _HISTORY_RESPONSE_BYTES:
            return result
        if len(entries) <= 1:
            raise ValueError("History entry exceeds the response limit.")
        dropped = entries.pop()
        cursor = dropped["cursor"]
        assert isinstance(cursor, str)
        next_cursor = cursor


def _output_page_text(page: OutputPage, *, base64_encoded: bool, tail: bool) -> str:
    def render(length: int) -> str:
        start = len(page.data) - length if tail else 0
        data = page.data[start : start + length]
        body = (
            base64.b64encode(data).decode("ascii")
            if base64_encoded
            else data.decode("utf-8", errors="replace")
        )
        offset = page.offset + start
        end = offset + len(data)
        return f"Bytes {offset}:{end} of {page.total_bytes} saved bytes.\n{body}"

    # The shell wraps this text in JSON and the bridge adds a newline.
    length = (
        bisect_right(
            range(len(page.data) + 1),
            MAX_SHELL_OUTPUT_BYTES,
            key=lambda n: len(json.dumps(render(n) + "\n")),
        )
        - 1
    )
    return render(length)


@dataclass
class XicRequestHandler:
    run: RunId
    research: WebResearchPolicy
    read: ReadWorkspaceFile
    search: SearchWorkspaceFiles
    patch: ApplyWorkspacePatch
    files: ListWorkspaceFiles
    instructions: ReadProjectInstructions
    commit: CommitChanges
    publication: PublishChanges | None = None
    read_output: ReadToolOutput | None = None
    search_output: SearchToolOutput | None = None
    read_history: ReadRunHistory | None = None
    search_history: SearchHistory | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)

    async def handle(
        self, request: Request, data: bytes, repository: str | None
    ) -> Reply:
        if (
            request.method != "POST"
            or request.path != XIC_REQUEST_PATH
            or len(data) > MAX_XIC_REQUEST_BYTES
        ):
            raise ValueError("Invalid xic request.")
        args, stdin = _decode_call(data)
        try:
            async with self._lock:
                result = await self.execute(args, stdin, repository)
        except GitCommandError as error:
            message = str(error)
            return Reply(
                HTTPStatus.BAD_GATEWAY,
                "text/plain; charset=utf-8",
                (message + "\n").encode(),
                reason=message,
            )
        return Reply(
            HTTPStatus.OK, "text/plain; charset=utf-8", (result + "\n").encode()
        )

    async def execute(self, args: list[str], stdin: str, repository: str | None) -> str:
        if not args or args in (["--help"], ["-h"]):
            return "Usage: xic COMMAND [ARGS]\n" + "\n".join(
                f"  {name:<20} {parser.description}"
                for name, parser in _COMMANDS.items()
            )
        name, *rest = args
        parser = _COMMANDS.get(name)
        if parser is None:
            raise ValueError("Unknown command. Run xic --help.")
        if rest in (["--help"], ["-h"]):
            return parser.format_help().rstrip()
        options = parser.parse_args(rest)
        if name in ("web-search", "web-fetch"):
            if self.research.mode == "disabled":
                raise PermissionError("Web research is disabled for this session.")
            hosts = (
                self.research.allowed_hosts
                if self.research.mode == "allowlist"
                else None
            )
            try:
                if name == "web-search":
                    return json.dumps(
                        await search_public_pages(options.query, hosts),
                        ensure_ascii=False,
                    )
                if options.offset < 0:
                    raise ValueError("Choose a nonnegative page offset.")
                source, text = await read_public_page(options.url, hosts)
            except SearchUnavailable as error:
                raise ValueError(str(error)) from error
            except (aiohttp.ClientError, TimeoutError, OSError, LookupError) as error:
                raise ValueError(
                    "Page retrieval failed. Check the URL or try again later."
                ) from error
            end = options.offset + _WEB_PAGE_CHARS
            return json.dumps(
                {
                    "url": source,
                    "text": text[options.offset : end],
                    "next_offset": end if end < len(text) else None,
                },
                ensure_ascii=False,
            )
        if name in ("output-read", "output-tail", "output-search"):
            return await self._output(name, options)
        if name in ("history-read", "history-search"):
            return await self._history(name, options)
        repo = options.repo or repository
        if not repo:
            raise ValueError("Select a repository with --repo owner/name.")
        match name:
            case "read":
                return await self.read.execute(
                    self.run, repo, options.path, options.start_line, options.line_count
                )
            case "search":
                return await self.search.execute(
                    self.run,
                    repo,
                    options.query,
                    options.path,
                    options.regex,
                    options.max_matches,
                )
            case "apply-patch":
                return await self.patch.execute(self.run, repo, stdin)
            case "project-instructions":
                return await self.instructions.execute(
                    self.run, repo, options.directory
                )
            case "list":
                return await self.files.execute(
                    self.run, repo, options.pattern, options.offset, options.limit
                )
            case "commit":
                return await self.commit.execute(self.run, repo, options.message)
            case "push" | "create-pull-request":
                return await self._publish(name, repo, options)
            case _:
                raise ValueError("Unknown xic command.")

    async def _history(self, name: str, options: argparse.Namespace) -> str:
        if name == "history-read":
            if self.read_history is None:
                raise ValueError("History retrieval is unavailable.")
            page = await self.read_history.execute(
                self.run, options.run, options.cursor, options.limit
            )
        else:
            if self.search_history is None:
                raise ValueError("History search is unavailable.")
            page = await self.search_history.execute(
                self.run,
                options.query,
                options.run,
                options.tool,
                options.kind,
                options.cursor,
                options.limit,
            )
        return _history_json(page)

    async def _output(self, name: str, options: argparse.Namespace) -> str:
        if name == "output-search":
            if self.search_output is None:
                raise ValueError("Saved output search is unavailable.")
            matches = await self.search_output.execute(
                self.run,
                options.execution_id,
                options.stream,
                options.query,
                options.offset,
            )
            return json.dumps({"byte_offsets": matches})
        if self.read_output is None:
            raise ValueError("Saved output retrieval is unavailable.")
        page = await self.read_output.execute(
            self.run,
            options.execution_id,
            options.stream,
            getattr(options, "offset", 0),
            options.limit,
            tail=name == "output-tail",
        )
        return _output_page_text(
            page, base64_encoded=options.base64, tail=name == "output-tail"
        )

    async def _publish(self, name: str, repo: str, options: argparse.Namespace) -> str:
        if self.publication is None:
            raise PermissionError("Publication is unavailable.")
        if name == "push":
            result = await self.publication.push(self.run, repo)
        else:
            result = await self.publication.open_pull_request(
                self.run, repo, options.title, options.body
            )
        if result is None:
            raise PermissionError("Publication was denied. Do not retry.")
        return result
