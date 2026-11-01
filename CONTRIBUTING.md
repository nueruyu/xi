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

`open_environment(image=...)` requires an explicit caller-selected OCI image.
The Python E2E fixture alone selects `python:3.11` (not yet VM-verified or
digest-pinned). Repository preparation/collection needs `git`, `tar`, `sh`,
`mkdir`, `rm`, `mktemp`, and `cp`; the core does not invoke guest Python. Select
an image with the project's toolchain and those utilities. The Python E2E fixture
additionally requires `python3` and runs stdlib unittest without pip.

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

API ownership is split across `environment.py` (VM/process/binary FS operations),
`workspace.py` (Workspace path only), `shell.py` (only `execute(command)` as a
model-facing text capability), and `git.py` (GitRepository, preparation,
raw tree snapshot, and diff collection). Git failures use `GitError`, defined
in `git.py`; generic workspace operations define no Git errors.
GitRepository holds only its Workspace. Preparation returns the repository and
its baseline commit ID as a tuple; trusted callers retain that ID separately
and pass it explicitly to `collect_diff(..., base_commit=...)`. A guest
`refs/xi/baseline` ref protects the preparation commit during normal amendment,
rebase, and GC. Collection uses the supplied ID, not HEAD or the current guest ref,
and rejects missing/invalid objects. This tolerates ordinary Git operations,
not arbitrary metadata tampering. Git blobs are read through one
`cat-file --batch` process per snapshot.

Diff collection copies the guest index into an operation-specific `mktemp -d`
directory, stages into that private index using `GIT_INDEX_FILE`, and streams
Git stdout directly through Environment. Original index bytes, staged changes,
and worktree contents are preserved; ignored files already in the index remain
tracked. No patch file or guest Python helper is involved. A shell trap removes
the private index on normal exit and Git failure; forced termination can leave
it until VM teardown. Concurrent workspace writers are not an atomic snapshot.

`prepare_repository(..., path="/workspace/project")` accepts an absolute unused
guest destination; its default is `/workspace/repo`. Existing targets are
rejected. A unique transfer TAR supports separate preparations in one VM.
The host TAR is deleted after transfer, and preparation never owns VM teardown.
Keep one `open_environment(image=...)` context around all task operations. State
cannot be resumed after VM destruction; no snapshots or persistent VM mechanism is added.

Environment is for trusted callers, not model-selected paths or host transfers.
Grant only `Tools[Shell]` to a future service. Workspace supplies cwd, not symlink
containment; Shell can access the whole guest. Commands return `CommandResult`
with byte stdout/stderr and retain a combined 1 MiB by default. Trusted callers can select `max_output_bytes` up to 5 MiB;
collection uses 5 MiB combined stdout/stderr. Binary reads also default to 1 MiB,
with a 5 MiB maximum. Shell returns `ShellResult` with UTF-8 replacement decoding;
Git returns raw patch bytes. Resource failures raise `EnvironmentOperationError`;
repository setup/Git failures raise `GitError`, without truncated success results.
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

## Concept eval v6 (opt-in)

This paid, tool-free Sefia experiment measures concept selection and model roles
for six change use cases. The English problem is
`evals/concept_modeling/problem.md`; its single `{candidates}` placeholder is
filled with 32 candidate names and definitions from `evals/concept_modeling/candidates.md`. The reusable Skill v3 is the packaged
`xi_core/skills/concept_selection.md` resource. Python loads these files without
duplicating the business specification or judgment rules in prompt literals.
The update-only evaluation task defines the four model roles; the reusable Skill
has no task-specific role labels and is carried in a typed dataclass.
The oracle and its rationale stay in eval-only code and are never inference
inputs. The problem defines which external information the application consumes
and which responsibilities and information are outside its scope. It covers
concepts needed for reading, decisions, and updates, including distinct concepts
that could be attributes of another model.
Each selected concept carries a free-text explanation, preserved in the JSON
report but not used in scoring. Run ordinary grading/loading tests without
credentials using pytest.

After locked workspace sync, use a dedicated, revocable, low-budget provider
key to opt into the live comparison:

```sh
uv run --locked --env-file .env python -m evals.concept_modeling.run \
  --repeats 3 --output artifacts/concept-eval.json
```

The runner compares three conditions: `baseline`, `skill_v3`, and
`skill_v3_two_stage`. The first two still use the same `gpt-4o-mini` model,
rendered task, schema, candidate order, and fresh session settings. The third
uses the same model and the reusable Operation Elaboration Skill to describe
each concrete operation and its required `reads` and `changes` from the
application scope and six use cases. It receives no candidate names or Concept
Selection Skill in this stage. In a separate fresh session, the model receives
the original task, the generated breakdown as non-authoritative context, and
Concept Selection Skill v3. All
conditions use the same final response schema and deterministic grading.

The report records case `incident_response_update_v6`, Skill version `v3`,
complete answers and reasons, the intermediate `operation_analysis` (including
each operation's description, reads, and changes) on each two-stage run, grading
diagnostics, three condition means, original and augmented prompt hashes, both
Skill hashes and the operation Skill version, and Joint F1 differences from
baseline and Skill v3. No
intermediate content is graded. Three repeats require twelve provider calls
rather than six. Never put provider credentials in the report. Low scores do
not fail the experiment; missing credentials, provider errors, and invalid
structured output do.

The restricted oracle has six required meanings (one candidate per meaning)
and 26 excluded candidates. There are no unscored candidates. The former
`operator` and `monitored_resource` choices have been removed, and
`incident` and `incident_response` are not aliases of `incident_case`.
Repeated selections still incur penalties. Kind accuracy is conditional on selected
required meanings. Joint F1 also accounts for omitted required meanings,
unsupported concepts, duplicate aliases, and wrong required kinds. The
`restoration_record` exclusion applies to this task only. See
[gold_rationale.md](evals/concept_modeling/gold_rationale.md) for every judgment.

The existing manual **LLM E2E** workflow runs the live comparison across all
three conditions and uploads `concept-eval-report`. Use a reviewed, trusted
branch; the secret is scoped only to the evaluation step, after dependency
installation. The existing provider
and coding/VM jobs remain independent. Inspect actual artifact values before
claiming an evaluation result. Do not tune the task, Skill, model, repetitions,
or oracle after seeing results. The v6 scope definition differs from
previous evaluation tasks; scores are not directly comparable. One case and three repetitions
per condition do not establish significance or skill generalization.

## Coding E2E (opt-in, real VM and LLM)

The `coding_e2e` marker runs a real model with Sefia and a real Microsandbox
VM. The model is granted only `Shell.execute`; the test independently checks
that `calculator.py` exists, runs the generated `add` function, checks the Git
patch, and verifies that the source checkout was not changed.

Use a dedicated, revocable, low-budget provider key and a host supporting
Linux KVM or macOS Apple Silicon virtualization:

```sh
uv run --locked --env-file .env pytest -m coding_e2e -q
```

The existing `LLM E2E` manual GitHub Actions workflow contains two independent
jobs: `live-smoke` and `coding-smoke`. The coding job enables KVM, runs the
existing Microsandbox E2E first, then runs the paid coding E2E. Its provider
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

Keep the CLI thin and put future coding behavior in `xi-core`. Follow
[docs/architecture.md](docs/architecture.md). Prefer direct code, concise comments,
and actual use cases over speculative interfaces. Write code, docs, commits,
and PR text in English. Update documentation when behavior changes.

## CI action versions

External actions are pinned by full commit SHA verified against upstream release
tags: checkout v7, setup-uv v10.3.2, and upload-artifact v7.0.2. Both setup-uv and
upload-artifact use Node.js 24. uv itself remains pinned to 0.12.23, and CI
installs from the committed lockfile.
