# Contributing

Requires Python 3.11+ and uv on the build host. Run commands from the repository root; there is one
virtual workspace, root `.venv`, and committed `uv.lock` for the Python packages.
CI uses Python 3.11 and uv 0.12.23.

Reusable packages live under `packages/`. List Python packages in
`tool.uv.workspace.members` in `pyproject.toml` and web packages in
`workspaces` in `package.json`.

```sh
uv sync --all-packages --dev --locked
uv run --package xi xi --help
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked ruff format .
uv run --locked pyright
uv run --locked pytest
uv run --locked pytest --cov=xi --cov-branch --cov-report=term-missing:skip-covered --cov-report=xml
uv build --package xi
uv build --package xi-git
uv build --package xi-github
uv build --package xi-sandbox
uv build --package xi-config
```

For dependency changes, update the appropriate manifest, run `uv lock`, sync,
and commit the root lockfile. The independent concept evaluation and provider smoke test use the released
Sefia 0.6 series through the root development group. Both packages include `py.typed` for strict type checking
of their installed imports. There is no coverage-percentage gate yet.

## TypeScript API client

Run `npm run api:generate` from the repository root after changing a public
xi API request, response, or route. This exports the FastAPI schema through
`uv` and regenerates `packages/xi-api-client/src/schema.ts`. Commit that file
with the API change so CI can check it. The client covers the public routes
in the schema and types the events received over SSE. Add API operations to
both the HTTP implementation and the local simulator in `@xi/api-client/mock`.

## Formatting

VS Code formats Python with Ruff and TypeScript/TSX with Prettier on save
when the recommended extensions are installed. Run the same formatters
from the repo root after installing the Python and npm dependencies.

```sh
uv run --locked ruff format .
npm run web:format
```

CI uses `ruff format --check .` and `npm run web:format:check` without writing files.
The npm formatting, build and test commands include the UI workspace package.
Regenerate the shared web environment defaults after changing the canonical
Python JSON with `npm run sync-defaults -w @xi/shared`; the web build checks parity.

## Architecture checks

Run the architecture checks from the repository root after the usual developer
setup (`uv sync --all-packages --dev --locked` and `npm ci`):

```sh
uv run --locked --no-sync repository-analysis check --policy .xi/repository.toml
```

The command does not install dependencies. Pass `--language python` or `--language typescript` to
check only projects in that language. Use `--policy PATH` to try another policy
without editing the checked-in file. CI runs the Python check and
`npm run web:lint:architecture` in separate jobs.

Import Linter checks Python package and layer dependencies. Ruff checks Python
module names. Both groups check layered folder layouts and file placement. The
Python checker also checks feature entry points, re-exports, and
symbol names. The TypeScript checker passes the selected policy to ESLint's
Node API without loading an ESLint configuration file. It checks dependencies,
feature entry points, filenames, symbol names, and xi-web's TanStack Query
import boundary. It still uses project `tsconfig.json` files for import resolution.

`.xi/repository.toml` lists the projects in the repository by ID in `[projects]`. Each project
sets its language, repository-relative root, and source directory. Other paths
and file globs within the project are relative to that root. Python projects
also specify their importable module in `[projects.<id>.options]`; TypeScript
projects can set `tsconfig` in the same section. Checker-specific settings
such as JSX restrictions are under `[architecture.projects.<id>.options]`. Layer keys are IDs used by dependency
rules, independent of their directory names. `allowed_entries` matches direct
children of a layer. Patterns with a trailing slash match directories, while
patterns without it match files. Omit the key to allow all entries, or set it
to an empty list to allow none. Python's
generated `__pycache__` directories are ignored. Set `feature_entry` only on
layers whose subdirectories act as features or adapters with a public entry point.
For a separate public surface, such as a family of variants or extension APIs,
add its exact project-relative file path to the project's `additional_entry_points`.
This does not expose neighboring files, expose the contents of a
subdirectory, or permit an otherwise forbidden layer dependency.

Use `architecture.projects.<id>.dependencies` for rules within that project and the optional
`architecture.workspace.dependencies` for rules between projects. In a workspace rule, each
`from` or `to` selector names a `project`; within a project rule, that project
is implicit. Use `layer` or `path` to narrow a selector, or omit both for the
project's source package. `scope = "direct"` rejects direct imports. Python
also supports `scope = "transitive"` and `layer_order` from outer to inner.
Rules spanning different languages are not supported.

Each `architecture.projects.<id>.naming` rule selects top-level declarations by project-relative
file glob and kind, then tests the name against `name_pattern` as a regular
expression. Overlapping rules all apply. Python recognizes `class` and
`function`, and treats enum subclasses as classes. TypeScript also recognizes
`interface`, `enum`, and `type_alias`. Use `placement` when the file
location itself needs checking independently of its declarations.

## Change impact analysis

The repository-analysis package discovers uv and npm projects and their
manifest dependencies. Repository-specific overrides and impact rules live in
`.xi/repository.toml`. Use the same analyzer locally:

```sh
uv run --locked --no-sync repository-analysis graph --policy .xi/repository.toml
uv run --locked --no-sync repository-analysis affected --policy .xi/repository.toml --base origin/main --head HEAD
```

Pull requests run affected package tests and their dependent projects. Main
and manual CI runs execute the full suite. Architecture and build checks
remain language-wide whenever that language is affected. Unknown inputs
and manifest changes trigger a full run; API schema generation is verified
when backend or API-client changes can affect it. Partial coverage artifacts
are labeled separately from full coverage.

## Test layout

Each package and the evaluation suite group tests under their own `tests/`
directory.

- `unit/` tests exercise a single component in isolation.
- `integration/` tests exercise boundaries, including the FastAPI and SQLite
  flow, local Git commands, and agent adapters with test models.
- `e2e/` tests exercise the complete browser journey or opt-in VM and provider
  workflows. The browser test runs in mock mode and does not require a provider.

Shared Python fixtures live in the nearest common `conftest.py`. The default
pytest run includes unit and integration tests and excludes the live E2E
markers. Vitest and Playwright discover their separate web test directories.

## Sandbox E2E (opt-in, no LLM)

Microsandbox 0.7.11 is pinned in `xi-sandbox`. Its wheels bundle the runtime: no
separate service is required. The released wheels cover Linux x86_64/ARM64
(glibc 2.28+) and macOS Apple Silicon (macOS 11+). A real VM requires accessible
Linux `/dev/kvm` or Apple Silicon virtualization. Windows wheels are upstream
preview; xi does not validate Windows VM operation. See the official
[SDK guide](https://github.com/superradcompany/microsandbox/blob/main/sdk/python/README.md)
and [runtime documentation](https://docs.microsandbox.dev/sdk/python/sandbox).

```sh
uv sync --all-packages --dev --locked
uv run --locked pytest -m sandbox_e2e -vv
```

The `sandbox_e2e` marker boots real VMs and runs without a provider key.
The [Sandbox E2E workflow](.github/workflows/guest-packages.yml) runs the suite
on Linux/KVM when a pull request changes `apps/xi`, one of its workbench
packages, the root Python dependency configuration or lockfile, or the workflow itself. This
covers changes to transitive code as well as to the VM adapter. It exercises guest editing, GitHub
operations, host checkout isolation, package downloads, command timeouts,
cleanup, and workspace recovery after worker exit. On a local machine, select `-m sandbox_e2e` on a host with virtualization.
The default pytest run excludes these tests.

`SandboxManager.temporary(SandboxConfig(image=...))` requires a caller-selected OCI image. The Python
E2E fixture uses the `python:3.11` tag. Choose a guest image with the project's
toolchain, Git and standard Unix utilities including `sh`, `awk`, `tar`, `mkdir`,
`rm`, `mktemp` and `cp`. The Python fixture also uses `python3` to run its sample
tests.

The host runtime may download the image on first use and needs its own registry
access and writable runtime storage (`MSB_HOME`, normally `~/.microsandbox`).
For a read-only home, set `MSB_HOME` to a writable host path before running.
Host image acquisition is separate from guest networking. Guest networking
uses `Network.none()` unless trusted application code supplies a Microsandbox
`Network` policy. See the [selective network example](docs/architecture.md#environment-configuration).
CPU count and memory in MiB are also configurable, defaulting to 2 and 1024.
These settings are never model-facing arguments.

Only trusted, clean Git repository roots with an existing HEAD are supported.
Staged, unstaged, and non-ignored untracked changes, plus submodules, are rejected.
Committed blobs are packaged directly using `git ls-tree` and `git cat-file`;
`export-ignore`/`export-subst` and checkout filters do not alter the snapshot.
Git paths, blob bytes, symlinks, and executable bits are preserved. Untracked
artifacts, Git history, and resolved LFS objects are not copied. TAR snapshots
above 50 MiB and diffs above 5 MiB are rejected.
Diffs are returned as exact bytes, including non-UTF-8 text and Git binary patches.
No changes are applied to the host, and no API keys, tokens, SSH agent, Docker
socket, or host source mounts are provided to the VM.

Use `xi_sandbox` for trusted VM, process, and binary file operations and for
the text-only `Shell` capability. Use `xi_git` for repository preparation, snapshots,
and diffs. The xi application’s
`SandboxGitExecution` adapter connects Git to the guest without adding a
Microsandbox dependency to `xi-git`. A `GitRepository` holds only its worktree path.
Git errors are defined in `xi_git.exceptions`; sandbox errors are defined in
`xi_sandbox.exceptions`.
Preparation returns the repository and
its baseline commit ID as a tuple; trusted callers retain that ID separately
and pass it explicitly to `collect_diff(..., base_commit=...)`. A guest
`refs/xi/baseline` ref protects the preparation commit during normal amendment,
rebase, and GC. Collection uses the supplied ID, not HEAD or the current guest ref,
and rejects missing/invalid objects. This tolerates ordinary Git operations,
not arbitrary metadata tampering. Git blobs are read through one
`cat-file --batch` process per snapshot.

Diff collection copies the guest index into an operation-specific `mktemp -d`
directory, stages into that private index using `GIT_INDEX_FILE`, and streams
Git stdout directly through Sandbox. Original index bytes, staged changes,
and worktree contents are preserved; ignored files already in the index remain
tracked. No patch file or guest Python helper is involved. A shell trap removes
the private index on normal exit and Git failure; forced termination can leave
it until VM teardown. Concurrent workspace writers are not an atomic snapshot.

`prepare_repository(..., path="/workspace/project")` accepts an absolute unused
guest destination; its default is `/workspace/repo`. Existing targets are
rejected. A unique transfer TAR supports separate preparations in one VM.
The host TAR is deleted after transfer, and preparation never owns VM teardown.
Keep one `SandboxManager.temporary(SandboxConfig(image=...))` context around all task operations. State
cannot be resumed after VM destruction; no snapshots or persistent VM mechanism is added.

Sandbox is for trusted callers, not model-selected paths or host transfers.
Grant only `Tools[Shell]` to a future service. Workspace supplies cwd, not symlink
containment; Shell can access the whole guest. Commands return `CommandResult`
with byte stdout/stderr and retain a combined 1 MiB by default. Trusted callers can select `max_output_bytes` up to 5 MiB;
collection uses 5 MiB combined stdout/stderr. Binary reads also default to 1 MiB,
with a 5 MiB maximum. Shell returns `ShellResult` with UTF-8 replacement decoding;
Git returns raw patch bytes. Resource failures raise `EnvironmentOperationError`;
repository setup/Git failures raise `GitError`, without truncated success results.
On output overflow, cancellation, or timeout, xi requests command termination
and waits up to five seconds for confirmation; a cleanup failure is reported.
Command deadlines include admission and output and use `CommandTimeoutError`.
Failed termination raises `CommandTerminationError` and invalidates the sandbox.
If admission fails, times out, or is cancelled without a handle, execution state
is unknown. The Sandbox rejects all subsequent operations: leave its context
to request SDK teardown, rather than assuming a command was never started.
Failure to confirm a known command's termination also invalidates the Sandbox.
A late handle is terminated; cleanup still has its separate five-second budget.
These are limits on xi's retained data, not a complete SDK/process memory quota.
They do not bound total VM lifetime, disk usage, or host image acquisition. See
[architecture](docs/architecture.md#trust-and-limits).

## Sandbox diagnostics

The sandbox package uses standard Python logging. For a reproduction with
command and VM lifecycle diagnostics, start the server from the repository root:

```sh
uv run --locked --env-file .env uvicorn xi.presentation.api.main:app --host 127.0.0.1 --port 8000 --log-config .xi/logging.json
```

The diagnostic configuration enables debug logs for sandbox, workspace,
tool cleanup, and tool execution summarization. Match the tool's execution ID with
`correlation`, then follow the operation and SDK handle IDs. The command
deadline, cancellation or original error is logged before termination;
termination logs distinguish kill, pending receive, and exit wait. The last
event age, guest PID when available, output byte counts, and live counts for
commands and managed processes are included. Abnormal events also list the
active operation, SDK handle, guest PID and correlation IDs. Exception messages
and tracebacks are recorded normally on the host for diagnosis. Command
arguments and guest output are not independently duplicated in these logs.
Exceptions can contain sensitive data; review logs before sharing them.
The configuration writes diagnostics to stderr; redirect it to a private log
file when collecting evidence. It does not issue extra commands inside a stuck
guest. Collect host and VM resource metrics separately when reproducing CPU
saturation.

For tool summarization, `tool_summary.inference` reports the Run ID, newly
visible terminal results and counts of received, accepted and rejected directives.
`tool_summary.rejected` records the reason; `tool_summary.accepted` records the
execution ID and original/summary byte sizes. These diagnostics distinguish no
model directive from a rejected directive without duplicating tool arguments,
results or summary text.

`SandboxManager` owns named and temporary VM lifecycles. `Sandbox` is the
trusted running-guest interface; its process executor and filesystem share only
the sandbox validity state. `Process` owns the guest process stream, input and
termination. The guest bridge separates request routing from listener lifecycle.

## Concept eval (opt-in)

The single `inference_refactoring` task asks the model to design a decorated
inference function's execution mechanism from scratch, showing its principal
Python code and design rationale.

Run locally:

~~~sh
uv run --locked --env-file .env python -m evals.concept_modeling.run \
  --repeats 5 --output artifacts/concept-eval.json
~~~

The manual **LLM E2E** workflow runs this one evaluation without a case
selection input. `include_other_e2e` defaults to false.

Generation uses `gpt-6-luna` with `reasoning_effort="none"`, and the
independent judge uses `openai/gpt-6.1-sol` with
`reasoning_effort="medium"` by default. Override using
`XI_E2E_MODEL` and `XI_E2E_JUDGE_MODEL`.

The judge rates four private criteria as `satisfied`, `missing`,
`contradicted`, or `uncertain`, based on the generated code. The
reported 0–1 score is the fraction marked satisfied, with score bounds
for uncertain judgments. Five runs per condition are generated and
judged by default. Reports contain raw answers, evidence and source hashes;
condition labels and Skill contents are hidden from the judge.

This is the English edition of the `inference_refactoring_code_v2` benchmark.
Compare scores only when the problem source hashes match.
See [evaluation principles](docs/concept-evaluation-principles.md).
Do not tune Skill guidance to the private evaluation criteria.

## Coding E2E (opt-in, real VM and LLM)

The `coding_e2e` marker runs a real model with Pydantic AI and a real Microsandbox
VM. The model is granted only `Shell.execute`; the test independently checks
that `calculator.py` exists, runs the generated `add` function, checks the Git
patch, and verifies that the source checkout was not changed.

Use a dedicated, revocable, low-budget provider key and a host supporting
Linux KVM or macOS Apple Silicon virtualization:

```sh
uv run --locked --env-file .env pytest -m coding_e2e -q
```

The `LLM E2E` manual GitHub Actions workflow has a separate `concept-eval`
job. The optional `live-smoke` and `coding-smoke` jobs are skipped by
default and run only with `include_other_e2e` selected. The coding job
enables KVM, runs the existing Microsandbox E2E first, then runs the paid
coding E2E. Its provider
secret is available only to the coding test step, not to checkout or package
installation; no key is passed to the guest VM. Run only on a reviewed/trusted
branch. A unit-test pass does not prove VM boot, isolation, or live inference.

## Live E2E (opt-in)

Use a separate low-budget, revocable provider test key. Copy `.env.example` to
`.env`, set `OPENAI_API_KEY`, and optionally override `XI_E2E_MODEL` (default:
`gpt-4o-mini`). Never put secrets in commits, logs, test snapshots, or PR text.

```sh
uv run --locked --env-file .env pytest -m e2e
```

This is a real, paid Sefia + LiteLLM tool-call round trip, bounded to eight
inference steps. Without a key the selected test fails clearly. Default pytest
excludes E2E, including in ordinary CI. A successful unit run does not establish
that live inference works.

For the manual **LLM E2E** workflow:

1. An owner configures `XI_E2E_OPENAI_API_KEY` in GitHub repository Actions secrets.
2. The workflow already exists on default `main`. Review the branch and its
   dependencies/workflow changes before manually selecting that branch in Actions.
3. Start the workflow on the reviewed branch. The `coding-smoke` job must first
   pass the real `sandbox_e2e` tests before running the paid `coding_e2e` test.
4. Inspect both job results and the actual VM/model test logs before reporting
   E2E success. Never claim success from mocked tests or an unrun workflow.

The provider key is scoped only to the live smoke-test step, which also checks
that it is present. Checkout, setup, and dependency installation receive no
provider key. The test uses `uv run --locked --no-sync` after the dedicated sync
step so dependency installation does not run with the key present.

Environment-secret protection can be added later if the repository plan supports
it; this setup assumes neither required reviewers nor private-repo environment
protection. No `pull_request_target` workflow exposes the secret to PR code.

## Conventions

Keep the CLI thin and put future coding behavior in `xi.application`. Follow
[docs/architecture.md](docs/architecture.md). Prefer direct code, concise comments,
and actual use cases over speculative interfaces. Write code, docs, commits,
and PR text in English. Update documentation when behavior changes.

## CI execution

The Python checks, Web checks and Web E2E jobs run independently. The Web E2E
job uses Vite's development servers and workspace source exports, so it does
not wait for the production build. CI runs Playwright with two workers and
installs only Chromium's headless shell and required system dependencies.
New commits on the same pull request cancel obsolete CI runs; main-branch
runs have independent concurrency groups.

## CI action versions

External actions are pinned by full commit SHA verified against upstream release
tags: checkout v7, setup-uv v10.3.2, and upload-artifact v7.0.2. Both setup-uv and
upload-artifact use Node.js 24. uv itself remains pinned to 0.12.23, and CI
installs from the committed lockfile.
