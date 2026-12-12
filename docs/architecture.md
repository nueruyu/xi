# Architecture

## Local workbench

- **Environment** is reusable configuration. It lists the VM image and the GitHub
  repositories a session can access. A session takes a copy of that configuration.
- **Session** is the unit of continued work. It keeps an effective environment
  and owns a stable workspace. Looking up a session does not boot a VM.
- **Workspace** is the session's editable checkout and files. A named
  Microsandbox instance and its disk implement it. Each run uses the same
  workspace, but stopping the VM preserves files rather than processes.
- **Run** is one execution of instructions against a session workspace. It
  owns its lifecycle, and the session records which run has exclusive use of
  the workspace. The worker starts a queued run and reserves its workspace in
  one transaction. It settles the run and releases the reservation only after
  cleanup. Runs in the same session execute in order. A queued run can be
  cancelled without stopping the current run. A run waiting for
  approval does not block work in another session.
- **Tool execution** is owned by the independent agent package. Each execution
  has a stable ID and model call reference. xi persists a ToolExecution entity
  containing the original arguments, state, result and optional summary. The
  observation use case updates the entity and appends the corresponding RunEvent
  in one transaction. Events retain the timeline; execution state is not rebuilt
  from events during normal reads. Recovery interrupts unfinished executions and
  releases the workspace.
- **Instruction** is one piece of user input regardless of whether it starts
  a run or is added during one. Delivery state belongs to its assignment to
  the run. The run is the source of truth for instructions and their delivery,
  including instructions never delivered before the run stopped. An optional
  client submission ID keeps retries from creating duplicate instructions.
- **Publication** distinguishes a proposal, permission to carry it out, and
  the fact that a commit was pushed or a PR is available. A proposal identifies
  the repository, branch, commit, and any PR inputs. Instruction text grants no
  authority. One-time approval applies to that proposal alone. A session grant
  covers later proposals for the same action, repository and branch until
  revoked, the session is deleted, or the server restarts. A prerequisite push and PR creation each use their own permission. Pending approval can
  preview the proposed commit against the workspace baseline, independently
  of the worktree snapshot captured at the end of the run.

Session jobs are transient execution records scoped to a session. The
application service selects queued jobs in session order, at most one per
session. The infrastructure worker runs different sessions independently. The in-memory repository stores job state;
the committed Run remains the durable execution request. Run use cases enqueue
and cancel jobs through the SessionJobQueue port within their transactions.
The in-memory adapter publishes those changes after a successful commit and in
commit order. ExecuteRun expresses workspace reservation, context construction,
inference, outcome recording, workspace release and summary registration in
its execution flow. Its private operations protect reservation, workspace
cleanup and outcome persistence from cancellation. Run use cases are
independent of job control and job results. The runtime worker owns task
execution and cancellation; job handlers invoke use cases, manage concurrent
title generation, notify summary updates and map Run outcomes to job outcomes.
SQLite contention is retried only by the transaction runner with a bounded
attempt count. Other transaction errors fail the job;
queued or reserved durable runs remain recoverable on restart, and later
runs cannot overtake an earlier queued or reserved run. Outcome persistence
releases the workspace and registers SessionSummarization through the completed
Run in the same transaction, ahead of later RunExecution jobs. A new or
recovered execution prepares the preceding finished Run if the session
checkpoint is behind it. Preparation is cancelled if no queued Run remains;
it shares the same target as any unconditional completion summary, which
takes precedence and is not cancelled with queued work. Startup recovery
registers queued executions only, with their required preparation; inactive
sessions are not summarized.
The worker does not poll Run state.
Composition wires the worker and its handlers; the API lifespan starts and stops it.

A session summary is a workspace overview, not an input to the coding agent.
Every Run starts a time-bounded title inference after reservation, using the
latest saved session summary, the new user instruction and recent Run summaries.
It runs alongside the agent; a fast Run may finish before the title inference
settles. A failed title inference leaves the previous title unchanged and does
not change Run outcome. A session summarization job selects at most the three
most recent finished Runs after the saved checkpoint and through its target
Run, including when the checkpoint is absent. It first reuses or generates
each Run summary independently, then updates the session summary in execution
order from each Run summary and the previous session summary. Each successful
update advances the checkpoint; omitted older Runs are not replayed. A failure
stops checkpoint advancement at the failed Run but does not prevent later
Run summaries from being generated. Committed progress is preserved and later
Run work can proceed using the context fallback. Both summary operations use the low model profile and retry
inference once. Title inference uses agent-context's DETAIL_FIRST strategy.
Session summarization completes before the next queued Run starts.
The generated title is a display fallback only. It becomes a saved session
title when a user chooses to apply it.
After an unexpected process exit, active runs become interrupted and their
reservations are released. They are not replayed. Process-local approvals
are separate from durable run state. Session deletion is blocked
by queued or running work. It removes the local workspace, tool output, and
application records. It does not remove remote branches or PRs.

The `agent` package owns the inference run, tool task admission, execution
state, waiting, background result delivery and cleanup. It receives ordinary
tool functions and exposes an SDK-independent observer and prompt receiver.
Pydantic AI and Harness imports are confined to its internal adapter.
The agent records acceptance before invoking the function, records lifecycle
events, and stops and drains its own tasks before returning to ExecuteRun.
xi's observer records those events in the Run history; workspace operations
own workspace-specific locking. A cleanup or lifecycle observation failure
leaves the Run recoverable on restart. User prompt delivery is reported as
an event and persisted by xi on the Run.

Control tools are executed and recorded like other tools, but excluded from
their own listing and waiting targets. A rejected call that did not execute
is recorded separately and cannot settle a previously accepted execution
even if the model reuses a call ID. Tool acceptance and actual start have
distinct timeline entries. The history API retains the existing event kinds.

While a model response is streaming, the live session feed shows the latest
text, reasoning or tool arguments being generated. Clients opt in to reasoning
so older clients do not display it as answer text. The SDK stream samples at
most once per 50 milliseconds and keeps up to 4,096 trailing characters. The
SSE feed replaces pending snapshots for the same preview and wakes when a
preview arrives or a database write commits.
Previews are transient and carry no history cursor. Reconnecting clients can
see the current preview. Completed text, readable reasoning and tool calls
follow the usual timeline and replay paths. Reasoning is stored as a run event
when a non-blank thinking part ends, independently of preview subscriptions.
The API requests readable reasoning through the SDK. Server-side model profiles
are defined in `xi-config` and configured in `xi.toml`. The composition root
currently resolves the Medium profile and supplies the agent configuration;
Low is used for run summaries. Environment and session
authorization policies remain separate.
Without a configuration file, legacy model and reasoning variables configure
all profiles uniformly. The built-in GPT-5.4 model uses low reasoning by default;
other models keep their provider defaults. Previews display only reasoning
text returned by the provider.
The live feed also carries the ID of the run whose workspace is opening. That
status clears when preparation ends and does not enter the run history.

The session timeline is a session read model. It projects run transitions,
instruction delivery and publication alongside execution observations such as
tool calls and workspace diffs. A run ID ties each entry to its source. The
cursor orders entries for SSE reconnects and is not part of an observation.
SQLite projects durable facts in the same transaction as the source change.
A failed run does not erase a successful push or PR. The agent estimates
history tokens directly from live model messages. It does not persist SDK
checkpoints; previously created checkpoint files are left untouched. Restart
recovery uses the application's durable run records, without replaying work.

The agent can read original recorded Run history through `xic history-read --run RUN_ID`
and find case-sensitive literal UTF-8 text with `xic history-search QUERY`.
Optional search filters are `--run`, `--tool` and `--kind`. The trusted current
Run fixes the session; a caller cannot choose a different session. The raw
history query service reads original instruction records and durable events,
not the compact UI projection or model summaries. Each field has a stable
instruction/event reference, a byte offset, and a cursor; read pages can
continue within a long field. Search additionally scans saved stdout and stderr
of finished shell executions. Output matches carry the execution ID, stream
(field) and byte offset for `xic output-read`. Search reports unavailable output
streams rather than claiming complete coverage when storage is missing. It
cannot recover information discarded by previous retention limits.

Both commands use bounded pages and opaque continuation cursors. A search
page may contain no matches but still have a next cursor; follow it until null.
Use the same search filters with the cursor. Continuations retain the initial
run/event high-water marks, so new history does not extend a search indefinitely.
The xic adapter also limits the escaped response so it fits a shell excerpt.
Transient progress and usage snapshots are not historical sources.

A Run owns its optional RunSummary, consisting only of a title and content.
Generated output is bounded by Unicode character counts: 60 for Run titles,
1,000 for Run summary content, 50 for generated session titles, and 600 for
session summary content. Each inference requests only the fields it uses;
the output schema and prompt share the same limit values. Invalid generated
output is corrected through the agent's structured output validation, not
truncated. Context token budgets remain independent of these limits.
SummarizeRun calls the RunSummarizer port using run identity and status and
persists its result separately from the original outcome. The infrastructure
adapter owns history access, prompts and Low-profile inference. Completed,
failed, stopped and interrupted executions are eligible; runs cancelled
before execution are excluded. Summary failure does not change Run status.

The xi infrastructure agent_interface feature owns model-facing coding
instructions, history representation, and summary prompts/output schemas.
Coding agents and context adapters select and execute work; the interface
formats it without storage access or inference. The independent agent package
retains instructions for its own execution protocols, including tool
summarization. Coding instructions distinguish requested scope from completion,
encourage progress after sufficient investigation, and require appropriate
verification before finishing. Tool summary diagnostics report directive counts
and rejection reasons without duplicating source content.

The independent agent-context package owns lazy representation selection,
budgeting and bounded excerpts. Its ContextSource lists candidate metadata
and loads only requested representations. xi's SqliteContextSource supplies
run-specific history and summaries without depending on application query
services. A shared SQLite history reader also backs agent-side history tools.
ContextService returns rendered text, and InferenceRequest does not depend
on library types or carry a duplicate context model. The default selection
strategy covers entries at their compact levels first and upgrades them in
priority order within each detail round. The detail-first strategy remains
available to maximize each higher-priority entry before the next one. Older
optional entries may be reduced or omitted; original records remain
retrievable. Only
mandatory context exceeding the budget is an error. Estimates use UTF-8
bytes divided by three and reserve prompt/tool and output overhead. The rolling session overview is not part of agent context. During a coding Run,
the model can emit tool-execution summary directives alongside normal tool calls
or its answer. The SDK adapter accepts only delivered terminal results and
replaces the original call arguments and result together in working history,
preserving the call/return protocol pairing. It removes the directives before
tool dispatch. A summary-only response receives one small acknowledgement so
the Run can continue. The SDK-independent summary manager accepts only a smaller
representation and records at most one summary per execution; on recording
failure the original stays in context. xi saves the summary on ToolExecution
and records a reference in the event log. Execution identity and state remain
available; important exit codes, errors and saved-output references belong in
the summary. The original arguments, results and stored streams are never
replaced. Run summarization prefers the execution summary
rather than the corresponding original details. Context-window enforcement is
a separate concern.

The tool execution inspector reads the persisted entity independently of the
conversation page. Terminal and summary events refresh only the inspected tool
call; reconnect refreshes the open inspection. Summary observations are not
conversation activities.

The web conversation opens on a page of recent runs and their history records.
The server fits runs into an estimated 256 KiB page, limited to 50 runs, and
defers long message bodies, large tool details, and captured patches. A single
run remains readable if its compact history alone exceeds the page target.
Older and newer pages are fetched relative to a run ID. Run count, queue
summary, and the live resume cursor do not depend on which page is visible.
Historical reads do not advance the live cursor.

The browser retains a contiguous, virtualized range around the reader. When
that range grows beyond its estimated 2 MiB or 200-run budget, it drops data
from the opposite end while keeping the scroll anchor. Removed pages can be
fetched again from the remaining boundary. Search, change review, and full
export use separate, on-demand reads. The instruction composer subscribes to
draft text independently of the conversation.

### Boundaries

`apps/xi` is one Python distribution, `xi`. The domain, application,
infrastructure, presentation, and composition boundaries are internal layers.
The CLI and API remain separate processes. `packages/xi-shared` owns the web
policy helpers and a generated snapshot of the Python environment defaults.

`xi.domain` holds concepts and repository contracts. Application packages
are grouped by feature, with module facades in `__init__.py`. Domain and
application use the same singular feature names, such as `session`,
`environment`, and `run`. Each feature keeps use case implementations in its
private `_use_cases/` package and DTOs, ports, and queries at the feature level.
Each use case, aggregate, and repository is in its own file. Domain identifiers
have distinct value types. HTTP and SQLite retain their existing string representations.
Use cases are the entry points and never invoke each other directly.

`application.tool_execution` owns live tool execution. `application.run` owns
Run lifecycle and the durable observations that associate calls with a Run.
The composition root passes each Run use case the cleanup operation it needs.
The coding agent receives the tool submission, listing and waiting use cases at
construction. Shell reports progress through its own use case. They share the
live execution repository. The task service owns task handles, result delivery
and workspace scheduling. The execution recorder serializes progress and terminal
observations for each execution. Run cleanup stops outstanding tasks before the
workspace detaches and coordinates final workspace release with new submissions. The SDK binds the
trusted run ID when submitting work. Submission waits up to ten seconds. A slow
call returns a receipt with the xi execution ID and current state. Status,
listing and waiting use recorded launch IDs to scope access to the current run.
The SDK delivers the original result to the model's original call ID.
SDK tool metadata preserves each tool’s registered name and concurrency policy.
Shell executions can overlap. Each shell receives a short-lived key bound to its repository on the host. Requests from
`xic` run in arrival order within a Run, including time spent waiting for approval.
Running commands can report a bounded preview to the live execution and timeline.
The Pydantic AI adapter delivers results
to the original model calls and exposes shell, wait, list and status as model tools. It binds them to the trusted run ID, which is never a
model argument. It reads or acknowledges follow-up instructions and records
stream observations through the run observation service. Repository operations
accept the trusted Run ID and resolve the attached workspace only in workbench
adapters. `CommandExecutor`, `RepositoryCommitter`, and `RepositoryFiles`
are ABC ports with explicit workbench implementations. Output and observation
callbacks remain callable values; the ports do not expose a workspace instance. The workbench change observer brackets attachment with snapshots and
compares revisions; it reports run and cumulative changes to the application’s
run observation service, which owns the recording transaction. The publication use case owns the
approval check, external write, and recording of successful effects. The
authorization service decides whether a grant covers the proposed operation.
Its confirmation inbox only exchanges requests and responses.
The session feature owns creation, effective settings, workspace reservations
and deletion. Run lookup and listing belong to the run feature. The history
feature reads the session timeline, archived message bodies and captured patches.
The session snapshot and replay envelope combine session, run and timeline read
models from one SQLite snapshot, so concurrent changes cannot leak across
projections. A session ID scopes the URLs without making the Session aggregate
responsible for those reads. Use cases map read models to API DTOs. A transaction
scope controls short
database writes; repositories never commit and VM, Git and model calls run
outside the scope. Workbench, SQLite, and Pydantic AI adapters live under
`xi.infrastructure`.

- `xi-git` owns Git objects, refs, snapshots, bundles, and protocol helpers.
  Worktree operations take an execution and transfer interface, not a VM.
- `xi-github` owns GitHub App credentials, GitHub requests, and pull requests.
  It uses `xi-git` and asks its caller to authorize classified repository operations.
- `xi-sandbox` owns Microsandbox lifecycle, persistent disks, guest I/O, and
  the shared transport. It has no dependency on either Git package or the workbench.
- The reusable packages expose their supported operations at the package root.
  The sandbox's `guest_bridge` is a separate optional capability. Exceptions
  remain in each package's `exceptions` module.
- `xi.infrastructure` maps a session to a VM and checkout and translates
  GitHub operations into application publication proposals.
- `xi.composition` wires concrete adapters and settings, including the run
  worker and event feed. `xi.presentation.api` owns the HTTP routes and server
  entry point. `xi.presentation.cli` is an HTTP client and does not depend on
  the server runtime.

The API routes reuse application DTOs and translate exceptions to HTTP. The
composition root holds one lazily constructed, instance-cached container. Run
the API with one server process on loopback. The frontend has domain,
application, presentation and infrastructure layers grouped by feature.
`@xi/api-client` defines the API contracts for environments, sessions, runs,
session history, and publication. Both HTTP and `@xi/api-client/mock` implement
those contracts with wire types generated from FastAPI's OpenAPI schema. The
mock runs locally with a shared session store and execution queue. The package
does not depend on React, Web models, or caches. The Web composition entry point
chooses the implementation. Query definitions call the API directly and convert
responses into Web models. Application functions own workflows and acquisition
policies. Hooks connect those operations to React state, subscriptions, and
lifecycle when needed. Domain rules and generic utilities are React-independent;
`lib` contains utilities without xi-specific dependencies. The initial history read requests the session and a page of
runs and events in one snapshot. `application/session-cache` reconciles snapshots and run
updates at their event cursors. `history` owns live synchronization, archive
loading, navigation plans and export data. `conversation-search` owns search
sources and archive search strategy. The composition root supplies the browser
worker and browser draft storage adapters. The independent `json-migration`
package validates versioned JSON and applies ordered migrations without
depending on storage, React, or Zustand. Browser adapters and the mock API
own their historical schemas and persist successful upgrades; runtime recovery
is separate from format migration. Simple scalar UI preferences are unchanged.
`SessionHistory` is a sequence of
`HistoryRecord` values. `RunHistory` is the display projection for one run,
with the start, progress and result records grouped with their tool call. `publication` owns
approval decisions and diff previews.
`application/queries` owns TanStack Query keys, query and mutation options, and
cache operations. Feature hooks choose when to fetch and synchronize local
state through feature-specific query operations. The composition root sets up
the query provider.
Presentation owns rendering, dialogs, form state, output formatting, keyboard
and focus behavior, and DOM scrolling. Keep calculations in ordinary functions
and use hooks only when React integration is needed.
Shared controls, layout primitives, Markdown and Git diff rendering come from
`coding-agent-ui`. The package owns control appearance, interaction primitives,
spacing variants and reusable content views. It does not import xi or own
workbench state. Pages compose xi feature components; the host provides the
color theme and owns feature-specific layout, persistence and responsive policy.
The CSS entry imports the library stylesheet and host theme only. The library
owns workspace navigation, conversation views, virtual item placement, the
composer, activity and approval presentation, usage and tabbed panes. Public
controls have semantic props and no arbitrary className or style overrides. Text utilities
are available separately from the React components.

The core workbench adapters own checkout preparation, session branches, client setup,
and attachment to a Run. Microsandbox owns boot, networking, and shutdown.
The bridge serves HTTP on a session-private host Unix socket registered with
Microsandbox on vsock port 5000. The workbench configures loopback routes for Git
and xic and a Unix socket for gh. One bridge dispatches all three clients.
Closing a client cancels its pending request. Closing a shell revokes its key
and cancels its outstanding handlers. The xic handler binds workspace,
publication, and Web research commands to the trusted Run.

The agent builds a Pydantic AI toolset with the handlers and instructions for
each run.
Activity associates progress with its invocation, and an approval request
emits a timeline event when it enters the confirmation inbox.

### GitHub publication

A host Git process prepares a bare origin after read authorization. A bundle
seeds the guest with the origin branches. The repository's canonical remote
and its Git HTTP transport are configured on each run, including resumed VMs.
The active session branch is `xi/session-<id>`.

Guest Git uses a loopback HTTP listener. GitHub CLI uses a Unix socket. Both listeners forward requests through the same vsock port to the host HTTP server. Closing the command cancels a pending proxy approval.

The host signs an App JWT to look up the installation and request a token for
the selected repositories and operation. It caches tokens under that exact
scope until shortly before expiry. Checkout, publication tools and the proxy
all authenticate as the same App. The guest receives repository data and
command results. The private key and installation tokens stay on the host.

The workbench publication command identifies the failed stage when reading
the remote branch, validating or importing a bundle, or pushing to GitHub.
The host logs and the command result include the exit code and any recognized
Git rejection reason, such as a non-fast-forward update. Raw Git output,
arguments and credentials are not included in these diagnostics.

Dulwich decodes Git request packets and validates ref names. xi approves the
actual branch and new commit before forwarding a single-branch push. For
GraphQL the host selects the requested operation and reads its repository
roots. GitHub evaluates the query with a repository-scoped read token,
including fields added to its schema later. Queries without explicit repository
roots use the selected workspace repository. Repositories in one query must
belong to the same installation. Repository GET requests use the same read
permissions. PR API responses can also return repository data, so the proxy
checks read access before the independent PR creation decision. It verifies the
remote head before and after approval, then forwards the REST or GraphQL
request using PR write permission.

The environment and session store verbatim TOML. A run gets separate VM HTTPS
and Web research policies from its session snapshot. The Web tools use the
host-side search and page readers; they can access public HTTPS sites, use a
separate allowlist, or be disabled. Changing the VM's effective HTTPS list
stops the old VM and preserves its entire writable OCI disk before switching
boot configurations. Later switches reuse that session-owned disk with the
original image digest. An unchanged list reuses the named VM. The repository access policy
resolves each operation from the session, its environment snapshot, then the
defaults. `xi-config` handles validation and precedence across named TOML
rules. xi owns the repository operation schema, the meaning of an owned
branch, defaults, and permission enforcement. The authorization service reads
the live session for each operation and manages approval and session grants. Read rules
govern remote access, including the initial seed. A repository skipped at startup
can be checked out on first use after read access changes in the same run.
The API relay uses the registered repositories even before checkout. Previously downloaded files
remain part of the workspace. The publication tools use the same authorization
service for the session branch and record completed publication effects.

## Sandbox ownership

`SandboxManager` opens named sandboxes with persistent storage, or creates
disposable sandboxes using its `temporary` context. Both return the same
`Sandbox` interface for trusted guest operations. `SandboxConfig` describes the
requested image, CPU count, memory, HTTPS allowlist, vsock endpoint and guest
environment. Disposable sandboxes also accept a native network policy.

Named sandboxes retain their existing storage paths and VM names. The boot
record compares the requested resources, allowlist, endpoint and environment
digest before reusing a VM. Older records use the historical resource defaults.
A changed startup configuration preserves the writable disk before replacing
the VM; changing the base image of an existing named sandbox is rejected.
No model tool receives a manager or trusted startup configuration.

## Standalone disposable workspace

`SandboxManager.temporary` and local tree snapshot helpers remain available
for standalone sandbox operations and smoke tests. Their baselines are synthetic
and are not used to publish workbench sessions.

## Environment configuration

Trusted application code selects the OCI image explicitly and may set CPU count,
memory in MiB, and Microsandbox's native `Network` policy. Defaults are 2 CPUs,
1024 MiB, and `Network.none()`. No custom network policy language, backend
interface, or resource configuration hierarchy is added. For example, a caller
can allow HTTPS to a particular registry and DNS to the guest gateway:

```python
from microsandbox import (
    Action,
    Destination,
    Network,
    NetworkPolicy,
    Protocol,
    Rule,
    TlsConfig,
)
from xi_sandbox import SandboxConfig, SandboxManager

registry_network = Network(
    tls=TlsConfig(),
    policy=NetworkPolicy(
        default_ingress=Action.DENY,
        rules=(
            *Rule.allow_dns(),
            Rule.allow(
                destination=Destination.domain("registry.npmjs.org"),
                protocol=Protocol.TCP,
                port=443,
            ),
        ),
    ),
)


# Use a reviewed image containing the project toolchain and preparation tools.
async def run_task(image: str) -> None:
    config = SandboxConfig(image, cpus=4, memory_mib=2048, network=registry_network)
    async with SandboxManager.temporary(config) as sandbox:
        result = await sandbox.execute(["git", "--version"])
        assert result.exit_code == 0
```

NetworkPolicy's default egress is deny. Additional registries, redirects, or
artifact hosts require explicit policy entries. Microsandbox enforces HTTPS hostname
rules by inspecting the request authority. Workbench VMs with allowed hosts enable
TLS inspection and configure pip, uv and Node.js to trust the guest interception CA.
Microsandbox verifies the upstream certificate. The default E2E
fixture keeps networking disabled. No host mounts, environment variables,
credentials, SSH agent, or Docker socket are supplied to the VM. The host runtime
may need its own registry access to acquire images, independently of guest policy.

## Task ownership and repository preparation

The trusted caller opens one sandbox per task and retains it through all
operations. SandboxManager owns the SDK async context and VM teardown.
Workspace, Shell, and preparation never create or destroy a VM.

`prepare_repository` accepts a trusted, clean local Git root and an unused guest
path, default `/workspace/repo`. Paths must be absolute, non-root, and contain
no parent traversal. Exclusive guest mkdir rejects an existing target. Distinct
preparations use distinct transfer TAR names. Partial preparation may leave
guest files; the caller still decides when to exit the environment context.

The snapshot enumerates raw `ls-tree -rlz` records and reads blobs using one
`cat-file --batch` process. It preserves paths (including long/non-ASCII/newline
names), blob bytes, symlinks, and executable bits. Git export attributes and
checkout filters do not transform it. A 50 MiB TAR limit is checked before blob
reads, during encoding, and after final padding. The host TAR is deleted after
transfer, including failures.

The host source and `.git` are not mounted or copied. No history, hooks, remotes,
credentials, ignored/untracked artifacts, or resolved LFS objects are transferred.
Dirty worktrees/indexes, non-ignored untracked files, missing HEAD, non-root paths,
and submodules are rejected. Host Git inspection disables fsmonitor and optional
index writes; source Git configuration must still be trusted.

Guest preparation requires Git, tar, sh, mkdir, and rm. Diff collection also
requires mktemp and cp. There is no guest Python dependency in core operations.
The chosen image supplies the project's toolchain; only the Python E2E fixture
requires Python and explicitly selects `python:3.11`, still unverified/unpinned.

Extraction preserves permissions. Guest Git is initialized with `git add --force
-A` to include tracked-but-ignored source files and an allow-empty baseline
commit. Preparation returns `(GitRepository(workspace), base_commit)`.
The caller retains the ID in host memory separately from the repository value
and passes it explicitly as `base_commit` to collection. GitRepository identifies
a Git repository on a Workspace and holds no comparison state. A guest
`refs/xi/baseline` ref pins the preparation commit during ordinary amend/rebase
and GC; moving/deleting the ref does not change the caller-held ID.

## Change collection

`collect_diff` validates the explicitly supplied `base_commit` ID and checks
that its commit exists. Callers choose the comparison base independently of
the GitRepository value. Comparing to the retained preparation ID, rather than
current HEAD, means committing, amending, or switching branches does not erase
task changes.
`--no-replace-objects` avoids guest replacement refs redirecting the comparison.
Missing objects and Git failures are errors, not empty successes. This tolerates
normal Git use; it is not authenticated integrity protection for arbitrary
metadata corruption.

One static shell command creates a private directory with `mktemp -d`, copies the
current index into it, and exports `GIT_INDEX_FILE` for subsequent commands.
A missing index is initialized from HEAD. Git adds current additions,
modifications, and deletions into that private index and compares it to the
baseline. The original index, staging distinctions, and worktree stay unchanged.
Copying the index also preserves knowledge of force-added ignored files.
Git may create blob objects while staging the private index; it does not commit,
move refs, or stage into the repository's real index.

`git diff --cached --binary --no-ext-diff --no-textconv` stdout is collected
directly through Sandbox's bounded command stream. The returned patch is
**bytes**, preserving non-UTF-8 text as well as Git binary patches. No patch
file, guest Python helper, or separate file read is used. The baseline is a
positional argument, never interpolated into shell source.

A shell trap removes the private index directory on normal exit and Git failure.
Forced termination or unknown admission can leave temporary files until VM
teardown. Concurrent collections use separate indexes; concurrent repository
writers are not an atomic snapshot. No returned patch is applied to the host.

## Standalone shell boundary

The standalone `Sandbox` returns byte-oriented results. `Shell` decodes
text for the model and exposes a command result with the exit code and both
output streams. Workspace supplies cwd, not confinement. The VM is the
isolation boundary. Host transfers and VM lifecycle are not model tools.

## Trust and limits

Sandbox.execute uses `exec_stream` and retains at most 1 MiB combined
stdout/stderr by default. Trusted callers may choose 1 byte through 5 MiB;
Git collection uses 5 MiB. Nonzero exit codes are values. Failed spawn, missing
terminal status, and overflow raise errors instead of returning truncated output.
Sandbox.read also returns bytes, default 1 MiB with maximum 5 MiB.

One deadline covers admission and output (0 < timeout <= 600 seconds).
Timeout, cancellation, overflow, or incomplete streams request kill and wait for
exit with a separate five-second cleanup budget. An in-flight read survives
cancellation through cleanup, so a terminal event read by the SDK is not lost.
Failure to confirm exit invalidates the Sandbox. Admission failure without
a handle may leave an unidentified guest command; all subsequent operations are
refused and the caller must exit the SDK context. Late handles are killed and
waited on rather than returning success after the deadline.

These caps bound retained buffers, not all native SDK memory, incoming chunks,
host Git metadata, or total process memory. Disk, image downloads, native
cancellation responsiveness, and total task lifetime are not fully bounded.
Creation failure/cancellation and orphan recovery are not fully tested.

The opt-in Sandbox E2E workflow exercises boot, edits, network access,
termination and teardown on Linux/KVM. Mocked SDK tests and local Git tests
do not validate those properties. This integration has not been
security-audited.

Destroying a VM loses its disk. No automatic recovery of an in-flight
tool, full-VM checkpoint, or long-term Memory is implemented.

## Development

Each member uses Hatchling and a src layout; root config owns Python 3.11, uv,
Ruff, strict Pyright, pytest, and coverage. Tests follow the module boundaries,
with one shared temporary Git fixture. Ordinary CI excludes paid `e2e` and
real-VM `sandbox_e2e`; neither credentials nor virtualization are needed for unit
checks. The web application uses an npm workspace and a committed lockfile.

## Tool output persistence

The model-facing shell streams stdout and stderr from the guest. It retains
bounded head/tail excerpts and writes the original bytes into a private host
storage root, grouped by session and keyed by the recorded execution ID.
The independent `persistent-storage` package handles filesystem access and
quota enforcement; it knows nothing about sessions, VMs or tools. The
submission use case passes its allocated execution ID directly to the registered
action. The Pydantic AI adapter binds it for the duration of the tool invocation.
`ExecuteWorkspaceCommand` resolves the session and delegates execution with
the trusted identities. The workbench command executor owns the capture
lifetime and returns only execution and storage metadata. Capture is a private
implementation detail of the file output store, not an application port.
The model adapter collects and formats its own bounded excerpts from the same
stream; the output store counts and persists raw bytes without knowing the
model representation.
Trusted callers that require complete in-memory results (including Git)
continue to use the bounded `Sandbox.execute` operation.

The shell reports exit status separately from output storage status. A quota
or storage failure stops saving the affected stream, not the command.
Cancellation and timeouts retain the bytes already collected. The agent can
use `xic output-read`, `xic output-tail` and `xic output-search` to retrieve
bounded ranges and literal-match offsets from saved streams in its own session.
Raw host paths are not exposed. Session deletion removes its stored outputs.
There is no automatic eviction. The limits apply to the output store, not all
host disk consumers, and do not provide power-loss durability.

Historical context is supplied as an assistant-authored working record before
the current user message, without fabricating a previous user request.
The historical records do not grant authorization or override current user instructions.

Agent execution and supporting inference use the same usage meter. xi stores
one cumulative record per run, purpose and inference ID, independently of
the inference result. It aggregates usage by purpose and into run and session
totals. Known costs and token counts remain visible when some measurements are
missing, with explicit incomplete flags. Legacy summaries have unknown usage
and cost, not zero cost. Supporting inference does not change the agent's
context-window and history-size statistics.
