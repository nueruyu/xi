# xi

xi is a local, single-user coding workbench. Create an environment with several
GitHub repositories, then open a session and give the agent a task. Conversation
and activity survive a server restart. Each session has its own lazily started
Microsandbox VM and keeps its edited files between turns.

## Packages

- `apps/xi-web` — React workbench, with HTTP and serverless mock modes.
- `apps/xi` — coding agent, application use cases, workbench adapters, HTTP service, and terminal client.
- `packages/xi-git` — Git worktrees, bundles, snapshots, diffs, and protocol helpers.
- `packages/xi-github` — GitHub App authentication, repository proxy, and pull requests.
- `packages/xi-sandbox` — Microsandbox lifecycle, guest operations, and guest bridge.
- `packages/xi-shared` — shared web policy helpers and generated environment defaults.
- `packages/coding-agent-ui` — independent React controls and coding-agent content views.
- `packages/xi-config` — server configuration, model profiles, and scoped TOML policies.
- `packages/agent-context` — provider-independent summarization and context construction.

## Setup

Building from source requires Python 3.11+, uv, Node.js 24+, and GitHub CLI for publication. Real runs
also need a host that supports Microsandbox (Linux with accessible KVM or macOS
Apple Silicon) and an image with Git and the project toolchain.

```sh
uv sync --all-packages --dev --locked
npm ci

# Frontend-only preview, no backend or credentials
npm run web:mock
```

### GitHub App setup

The operator of the xi server registers one GitHub App under a personal account
or organization. For a local xi server, a private App on the account that owns
the repositories is sufficient. To support other accounts, allow them to
install the App and select their repositories. Keep the App private key on
the server that issues installation tokens.

1. In GitHub developer settings, create a GitHub App. Set its homepage to the
   xi project URL and disable webhooks. Grant **Contents** and **Pull requests**
   read and write access for ordinary pushes and PR creation. For read-only
   use, set both to read-only. Keep **Metadata** read-only. CI details can use
   read access to **Checks**, **Commit statuses**, and **Actions**. Issue data
   can use **Issues** read-only. Leave organization and account permissions
   unset. The push token does not request **Workflows** write access.
2. Install the App with **Only select repositories** and choose the repositories
   xi may access.
3. Generate a private key and save the PEM file outside your checkouts. Copy the
   App's **Client ID**. Set `XI_GITHUB_APP_CLIENT_ID` and
   `XI_GITHUB_APP_PRIVATE_KEY_FILE` in the server's environment or `.env`.

```sh
cp .env.example .env
# Set both GitHub App settings and OPENAI_API_KEY in .env.
uv run --locked --env-file .env uvicorn xi.presentation.api.main:app --host 127.0.0.1 --port 8000
# In a second terminal:
npm run web
```

Copy `xi.example.toml` to `xi.toml` in the server working directory to
configure the Low, Medium, and High model profiles, then restart the API server.
Set `XI_CONFIG_FILE` to use a different file. Each profile can specify a model
identifier, reasoning effort, optional temperature, maximum output tokens, and
`context_window` (the model context budget). All three profiles must be present.
Choose Low, Medium, or High in the Composer for a new run. The selection
controls the coding model and context budget, including for queued runs. Medium
is the default. The browser keeps the selection per session, independently of draft
text, across reloads. The Run inspector shows the selected profile. Follow-ups keep the current run's profile and summarization still uses
Low. Open the info button next to the selector to compare each
profile's coding model and requested reasoning effort. Provider credentials
remain in environment variables. Without a context_window override, the context
builder uses a 32,768-token budget and estimates tokens from UTF-8 bytes divided
by three. Older run summaries can be reduced to titles or references, or omitted
from context when necessary; the original history remains retrievable.

If no configuration file is present, `XI_MODEL` and `XI_REASONING_EFFORT`
continue to configure all three profiles identically. A configuration file takes
precedence over these legacy variables.

`reasoning_effort` accepts `none`, `minimal`, `low`, `medium`, `high`, `xhigh`,
and `max`. These are requested reasoning levels, not guaranteed model
capabilities. Supported levels vary by provider and model. Pydantic AI
translates the request into provider-specific settings; the effective effort
may differ, and `none` does not guarantee reasoning is disabled. When effort
is omitted, the built-in GPT-5.4 model uses `low`; other models use their
provider defaults. Unsupported settings may be rejected at inference time.

Open [http://localhost:5173](http://localhost:5173). The VS Code launch
configurations offer the same two modes. The service is for one user on
loopback, not for deployment on a public interface. Run one API process per data directory.
After an unexpected shutdown, restart the API with the same data directory and reopen the session.
A new instruction starts a fresh run against the saved worktree.

Add HTTPS GitHub URLs or `owner/repository` identifiers in **Environments**.
Existing sessions keep the VM image and repository list they were created with.
All listed repositories are cloned on the first instruction, not when you
navigate to the session. During a run, use **Add to current run** to deliver an instruction at the
next model call, or **Queue next run** to start a separate run. **Stop run** ends the current run while keeping the workspace and
history. Already queued runs are not cancelled. Open **Details → Changes** in the session header to review the latest saved workspace diff for
each repository. Drag the divider to resize the pane beside the conversation. On narrow screens
the pane fills the session area. Close it to return to the same conversation and draft. Choose an individual run to compare its starting and final file contents, including uncommitted changes. **View run changes** opens that comparison directly from the conversation. Older runs retain their original workspace snapshots. Deleting a session removes local data and the VM, not branches
or pull requests already pushed to GitHub.

The agent can list paths by glob, read the root and nested `AGENTS.md` guidance for a directory, search the working tree (including non-ignored new files), read numbered line ranges, and apply contextual unified diffs inside a selected repository. These tools work without a guest Python installation. Shell remains available for builds and tests. Expand a running shell command to see the latest stdout and stderr while it runs. Output previews are refreshed at most once per second and keep the last 2 KiB of each stream. Commands that produce no output still show elapsed time.

Each run records model requests, successful tool calls, and token usage as responses arrive. Expand **Run cost** in a response or open **Details → Usage** for the whole session. The amount in USD uses provider pricing when available or the SDK's model price estimate. A missing price or an older run without usage leaves the total unavailable. Counts show the recorded usage so far. Cache and reasoning tokens are already included in the input and output counts. **History tokens (estimated)** is a rough size-based estimate of saved conversation messages, distinct from cumulative input tokens. The peak context-window percentage estimates the highest single-request usage from model responses and the model's known context limit; it is omitted when that limit is unknown. Session usage shows the latest recorded history estimate and the highest context-window usage across its runs. The Changes pane shows a bounded Git diffstat when a patch exceeds 5 MiB.

Each tool execution gets an ID from xi. The agent waits up to 10 seconds for the initial result. A slow call continues in the background and delivers its result to the original model call. The agent can perform independent work, report progress, inspect one execution with `get_tool_status`, list the run’s executions with `list_tool_executions`, or use `wait_tools` to wait for a completion. A running command supplies a bounded preview of stdout and stderr. Shells can overlap. xi serializes `xic` requests within each run. Wait for a write to complete before reading its effects. The guest shell has a 10-minute execution deadline.

Web research is enabled for public HTTPS sites by default in new environments. No search account or API key is required. `xic web-search` uses DDGS metasearch and returns up to five distinct sources; a query may be sent to multiple search engines. A host allowlist is included in the query and xi independently filters the returned URLs, omitting obvious binary and download links; it does not select which search engines receive the query. `xic web-fetch` reads a public HTTPS page and returns its text and source URL. The Web research policy applies to search results, fetched pages and redirects. If search is unavailable, the agent can fetch a known URL.

Press **Ctrl+Enter** (or **Cmd+Enter** on macOS) to send. During a running task the shortcut adds the instruction to the current run. Use **Queue next run** to schedule a separate task. Enter inserts a newline. Messages support GitHub Flavored Markdown. Both **Changes** and the proposed commit preview group diffs by file path. Copy buttons preserve the original Markdown, code, and file patches, including patch lines beyond the visible preview.

Use **Session actions → Export session** in the session header to copy or download the conversation as Markdown. The export includes all runs and their recorded tool arguments and results, including archived activity. Large outputs retain any truncation markers from the stored history.

New environments use Python 3.11 and Node.js 24 together. Select the Python-only
image or enter any OCI image reference in the VM image field.

Set VM HTTPS access in **Environment policy (TOML)**. New environments allow
`pypi.org`, `files.pythonhosted.org`, `registry.npmjs.org`, and `api.nuget.org`.
The session inherits the environment at creation. Both editors preview the
effective VM and Web research settings. Session edits apply to the next run.
Files on the session disk survive VM network changes.

```toml
[network.allowed_https_hosts]
add = ["docs.pydantic.dev"]
remove = ["api.nuget.org"]
```

An empty override inherits all hosts. Set `inherit = false` to start from an
empty list. Adding a host then allows only that host in the VM.

Web research has its own section:

```toml
[web_research]
mode = "allowlist"
allowed_hosts = ["ai.pydantic.dev"]
```

Use `mode = "public"` for public HTTPS sites or `mode = "disabled"` to turn off
both web tools. Set `allowed_hosts` only in allowlist mode. Omit the section in
session overrides to inherit it from the environment snapshot. Web-only changes
do not recreate the VM. When upgrading from the old stored host lists, existing
environments and sessions keep their previous Web research scope.

For a project with a committed `uv.lock` and pytest in its dev dependencies, run these commands in the guest repository with the default image:

```sh
python3 -m pip install --user uv
python3 -m uv sync --dev --locked
python3 -m uv run --locked python -m pytest
```

Using `python3 -m uv` also works when the user install directory is outside `PATH`. PyPI needs `pypi.org` and `files.pythonhosted.org` on port 443. Other indexes and dependencies with external URLs need their own allowed hosts. Choose an image with a Python version supported by the project.

Set repository access in **Environments → Environment policy (TOML)**. Each session
inherits the environment text at creation. Open **Details → Settings** for the session
to override individual entries. Both editors can preview the [TOML template](apps/xi-web/src/presentation/environment-policy/). **Insert template** fills an empty editor with the registered repositories. Uncomment an operation to change its permission. Both editors validate
repository names, keys and decisions on save.

```toml
[repositories."example/project"]
read = "allow"
push.managed = "ask"
push.create = "ask"
push.other = "deny"
create_pull_request = "ask"
```

With an empty policy, reads are allowed, other-branch pushes are denied, and
session-branch pushes and PR creation each prompt. An explicit `ask` requires a
fresh decision. A one-time PR approval covers creation only. A commit already
on GitHub can be proposed directly. Temporary session grants are revocable
and expire when the server restarts.

Inside a repository, use `git fetch origin`, `git push origin HEAD`,
`gh pr view 56`, or `gh pr diff 56`. The host authenticates Git and GitHub API calls with
short-lived App installation tokens. Guest images need Git. The shared relay uses socat. When the guest lacks a vsock-enabled socat, xi obtains it from a digest-pinned Alpine tool image through Microsandbox. The first use needs the image cached or accessible to the host. The guest uses sh and curl or BusyBox wget for xic. Install gh in the image, or use a Linux host with a matching
architecture and gh available. The proxy travels over the VM’s registered vsock port,
including in offline environments. It supports one branch per push and PRs
within the same repository.

Use **Find session** (Ctrl+K or Cmd+K outside input fields) to search session titles, environments and repository names. Use the session’s options menu or `xi rename SESSION_ID TITLE` to change its title.

## Terminal workbench

With the API running locally, use the same sessions from a terminal:

```sh
uv run xi environments
uv run xi new ENVIRONMENT_ID --title "Review parser"
uv run xi send SESSION_ID "Find the parser and run its tests" --wait
uv run xi show SESSION_ID
uv run xi watch SESSION_ID RUN_ID
```

`xi sessions` lists session IDs and their work state. `xi show` lists run IDs. Use `xi show SESSION_ID RUN_ID` to read the original instruction and see which follow-ups reached that run. In the browser, **Use in draft** puts an undelivered follow-up back in the composer. **Append to draft** preserves text already there. `xi watch` replays the run, follows activity, and returns zero when it completes successfully. Ctrl+C exits the watcher and prints a command to resume after the last event. Use `xi watch SESSION_ID RUN_ID --after EVENT_ID` to skip previously read history. Use `xi stop SESSION_ID RUN_ID` to stop a running task or `xi cancel SESSION_ID RUN_ID` to remove a queued one. Pass `--follow-up RUN_ID` to `xi send` to deliver an instruction to a running task. Use `-` for a prompt from stdin. If delivery cannot be confirmed, repeat the same `xi send` command with the printed `--submission-id` and the original input to recover the accepted run or follow-up.

In the browser, **Review request** below the session header shows the proposal, its permission scope, and the commit diff when available. When a run asks to publish, use the workbench or a second terminal to inspect the exact commit and choose a decision:

```sh
xi approvals list SESSION_ID
xi approvals review SESSION_ID REQUEST_ID
xi approvals decide SESSION_ID REQUEST_ID
```

The interactive prompt accepts `once`, `session` or `deny`. Enter leaves the request pending. Pass the decision as the final argument in scripts. A session grant is scoped to the action, repository and branch. Use `xi approvals revoke SESSION_ID ACTION REPOSITORY BRANCH` to revoke it.

Place `--json` before the subcommand for machine-readable output. Watch mode emits one JSON event per line. The default API is `http://127.0.0.1:8000/api`; use `XI_API_URL` or `--api-url` for another local instance.

## Quality checks

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
uv run --locked pytest
npm run web:build
npm run web:test
npm exec -w xi-web -- playwright install chromium
npm run web:e2e
```

## Standalone disposable workspace

The trusted caller owns one Microsandbox environment per task, prepares a clean,
committed local repository, and uses a Shell capability inside that same VM:

```python
from pathlib import Path
from xi.infrastructure.workbench import SandboxGitExecution
from xi_git import collect_diff, prepare_repository
from xi_sandbox import SandboxConfig, SandboxManager, Shell, ShellResult


async def check_repository(
    source: Path, image: str, command: str
) -> tuple[ShellResult, bytes]:
    async with SandboxManager.temporary(SandboxConfig(image)) as sandbox:
        git = SandboxGitExecution(sandbox)
        repository, base_commit = await prepare_repository(
            git, source, path="/workspace/project"
        )
        shell = Shell(sandbox, repository.path)
        result = await shell.execute(command)
        patch = await collect_diff(git, repository, base_commit=base_commit)
        return result, patch
```

This does not infer a coding task, share host source mounts, apply the patch,
or add a CLI command. Workspace is a cwd, not a security boundary: Shell may
access other paths **inside the VM**. Expose only Shell, not Sandbox, to a
future model. Workspace state is lost when the sandbox is destroyed;
VM snapshots/resumption are not implemented. Changes are compared against the
explicitly supplied base commit even if Shell commits them; missing comparison
metadata fails clearly instead of returning an empty patch. Collection preserves the guest index
and its staging state. Sandbox output and patches are bytes; Shell decodes
text with UTF-8 replacement. Guest Python is not required by the core
operations. Select an image with Git, the documented preparation tools, and your
project toolchain. Trusted callers can set CPUs, memory (MiB), and a Microsandbox
network policy; networking is disabled by default. See the
[policy example](docs/architecture.md#environment-configuration) for selective access.

Verify VM behavior on a host with hardware virtualization:

```sh
uv run --locked pytest -m sandbox_e2e -vv
```

See [CONTRIBUTING.md](CONTRIBUTING.md#sandbox-e2e-opt-in-no-llm) for prerequisites
and limits. Ordinary CI needs no virtualization.

## Live coding smoke test

The opt-in coding E2E uses a real Pydantic AI model and a named Microsandbox VM
to implement and verify a small change. It restarts the same sandbox and checks
that the workspace still contains the change, and that the host checkout was
unchanged. It does not publish to GitHub.

```sh
uv run --locked --env-file .env pytest -m coding_e2e -q
```

The test needs working virtualization and `OPENAI_API_KEY`. It is separate
from the Sefia-based benchmark and from the browser mock tests.

## Conceptual design evaluation (opt-in)

The single `inference_refactoring` benchmark compares fresh Python designs
with and without the unchanged [Concept Extraction and Integration Skill](apps/xi/src/xi/skills/concept_selection.md).
It asks the model to redesign an `@infer` execution loop from scratch
and show key Python code.

An independent judge evaluates four private criteria: the lifetime of one
decorated-function invocation, the abstraction for choosing the next inference
action, an individual decision versus an entire run, and conceptual
coherence. Each criterion receives `satisfied`, `missing`,
`contradicted`, or `uncertain`. The score is the 0–1 fraction of
satisfied criteria, with uncertainty bounds. The report includes raw
designs, judgments, and source hashes.

Run locally with a configured provider key:

~~~sh
uv run --locked --env-file .env python -m evals.concept_modeling.run \
  --repeats 5 --output artifacts/concept-eval.json
~~~

Generation defaults to `gpt-6-luna` without reasoning and judging to
`openai/gpt-6.1-sol` with medium reasoning. The manual **LLM E2E** workflow
runs this evaluation; `include_other_e2e` optionally enables independent
provider and coding smoke tests. Ordinary CI uses mocked tests.

See [evaluation principles](docs/concept-evaluation-principles.md) and
[contributor instructions](CONTRIBUTING.md#concept-eval-opt-in).

## Live LLM test

To opt in locally, copy `.env.example` to `.env`, set `OPENAI_API_KEY`, then run:

```sh
uv run --locked --env-file .env pytest -m e2e
```

The test makes a real Sefia + LiteLLM call and checks that a lookup tool executed
and its exact returned value was used. It incurs provider API usage. Ordinary
tests do not require network access or credentials. Explicitly selecting E2E
without a key fails; it does not skip. Production code does not load `.env`.

The manual GitHub Actions workflow **LLM E2E** uses the
`XI_E2E_OPENAI_API_KEY` repository secret. See [CONTRIBUTING.md](CONTRIBUTING.md)
for secret setup and branch-trust requirements, and
[docs/architecture.md](docs/architecture.md) for package boundaries.
