# Contributing

Requires Python 3.11+ and uv. Run commands from the repository root; there is one
virtual workspace, root `.venv`, and committed `uv.lock` for both packages.
CI uses Python 3.11 and uv 0.12.23.

```sh
uv sync --all-packages --dev --locked
uv run --package xi-cli xi --help
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked ruff format .
uv run --locked pyright
uv run --locked pytest
uv run --locked pytest --cov=xi_cli --cov=xi_core --cov-branch --cov-report=term-missing:skip-covered --cov-report=xml
uv build --package xi-core
uv build --package xi-cli
```

For dependency changes, update the appropriate manifest, run `uv lock`, sync,
and commit the root lockfile. Sefia uses the compatible released 0.6 series from
PyPI, not a Git checkout. Both packages include `py.typed` for strict type checking
of their installed imports. There is no coverage-percentage gate yet.

## Sandbox E2E (opt-in, no LLM)

Microsandbox 0.7.11 is pinned in `xi-core`. Its wheels bundle the runtime: no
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

This marker boots real VMs and never uses an LLM or provider key. It is excluded
from ordinary pytest/CI and from `-m e2e`, which selects the existing **paid LLM**
test only. Explicit sandbox selection fails on missing virtualization rather
than skipping. This cloud machine has no `/dev/kvm`: sandbox E2E has not reached
VM execution here. Use a supported host to verify image tools, actual isolation,
timeouts, and SDK cleanup; mocked unit results do not establish these properties.

The candidate guest image is `python:3.11` (not yet VM-verified or digest-pinned).
It must provide `python3`, `git`, `tar`, `sh`, `mkdir`, and `rm`; missing tools fail setup/tests.
The host runtime may download the image on first use and needs its own registry
access and writable runtime storage (`MSB_HOME`, normally `~/.microsandbox`).
For a read-only home, set `MSB_HOME` to a writable host path before running.
Host image acquisition is separate from the guest's `Network.none()` policy.
Do not add guest networking to install dependencies: the integration fixture
uses stdlib unittest without pip.

Only trusted, clean Git repository roots with an existing HEAD are supported.
Staged, unstaged, and non-ignored untracked changes, plus submodules, are rejected.
Committed blobs are packaged directly using `git ls-tree` and `git cat-file`;
`export-ignore`/`export-subst` and checkout filters do not alter the snapshot.
Git paths, blob bytes, symlinks, and executable bits are preserved. Untracked
artifacts, Git history, and resolved LFS objects are not copied. TAR snapshots
above 50 MiB and diffs above 5 MiB are rejected.
Diffs must be UTF-8 text; binary changes use Git's binary patch encoding.
No changes are applied to the host, and no API keys, tokens, SSH agent, Docker
socket, or host source mounts are provided to the VM.

API ownership is split across `environment.py` (VM/process/binary FS operations),
`workspace.py` (Workspace path and repository preparation), `shell.py` (only
`execute(command)` as a model-facing capability), and `git.py` (raw tree snapshot
and diff collection). The old sandbox entry point is removed with no alias.
Workspace keeps the preparation commit ID in trusted host memory; a guest
`refs/xi/baseline` ref protects it during normal amend/rebase/GC. Collection uses
the host ID, not HEAD or the current guest ref, and rejects missing/invalid
objects. This tolerates ordinary Git operations, not arbitrary metadata tampering.
Git blobs are read through one `cat-file --batch` process per snapshot.
Patch files use unique private guest directories and exclusive, no-follow
creation, with cleanup after collection, including read/diff failures. A broken
or uncertain environment can prevent cleanup until VM teardown.

Prepare only into an unused `/workspace/repo`; a second preparation is rejected.
The host TAR is deleted after transfer, and preparation never owns VM teardown.
Keep one `open_environment()` context around all task operations. State cannot be
resumed after VM destruction; no snapshots or persistent VM mechanism is added.

Environment is for trusted callers, not model-selected paths or host transfers.
Grant only `Tools[Shell]` to a future service. Workspace supplies cwd, not symlink
containment; Shell can access the whole guest. Commands retain a combined 1 MiB
stdout/stderr. Binary reads default to 1 MiB with a trusted-caller maximum of
5 MiB; diffs use that 5 MiB limit and decode UTF-8 at the Git layer. Resource
failures raise `EnvironmentOperationError`; repository setup/Git failures and
invalid diff UTF-8 raise `WorkspaceError`, without returning truncated results.
On output overflow, cancellation, or timeout, xi requests command termination
and waits up to five seconds for confirmation; a cleanup failure is reported.
Command deadlines include admission and output and use `ExecTimeoutError`.
If admission fails, times out, or is cancelled without a handle, execution state
is unknown. The Environment rejects all subsequent operations: leave its context
to request SDK teardown, rather than assuming a command was never started.
Failure to confirm a known command's termination also invalidates the Environment.
A late handle is terminated; cleanup still has its separate five-second budget.
These are limits on xi's retained data, not a complete SDK/process memory quota.
They do not bound total VM lifetime, disk usage, or host image acquisition. See
[architecture](docs/architecture.md#trust-and-limits).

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
2. Merge the workflow into default `main` before trying to dispatch it through
   GitHub Actions. Bootstrap PR creation does not trigger this workflow.
3. Dispatch only on a reviewed, trusted branch. Review workflows, dependencies,
   and tests first: checked-out code can read the key even on GitHub-hosted runners.
4. Inspect the actual workflow result before reporting E2E success.

The provider key is scoped only to the live smoke-test step, which also checks
that it is present. Checkout, setup, and dependency installation receive no
provider key. The test uses `uv run --locked --no-sync` after the dedicated sync
step so dependency installation does not run with the key present.

Environment-secret protection can be added later if the repository plan supports
it; this setup assumes neither required reviewers nor private-repo environment
protection. No `pull_request_target` workflow exposes the secret to PR code.

## Conventions

Keep the CLI thin and put future coding behavior in `xi-core`. Follow
[docs/architecture.md](docs/architecture.md). Prefer direct code, concise comments,
and actual use cases over speculative interfaces. Write code, docs, commits,
and PR text in English. Update documentation when behavior changes.

## CI action versions

External actions are pinned by full commit SHA verified against upstream release
tags: checkout v7, setup-uv v10.3.2, and upload-artifact v7.0.2. Both setup-uv and
upload-artifact use Node.js 24. uv itself remains pinned to 0.12.23, and CI
installs from the committed lockfile.
