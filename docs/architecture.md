# Architecture

```text
xi-cli (unchanged help/version entry point) -> xi-core

Trusted task caller
    open_environment() -> Environment -> Microsandbox 0.7.11
        prepare_repository(environment, repo) -> Workspace(path, baseline_commit)
        Shell(environment, workspace).execute(command)
        collect_diff(environment, workspace) -> patch string
```

`Environment` is a concrete VM capability, not a backend interface. It knows
Microsandbox, argv execution, and guest filesystem paths; it knows nothing about Git,
repositories, Sefia, or LLMs. `Workspace` is a frozen location value with an optional
trusted repository baseline ID, no VM handle, and no lifecycle. `Shell` owns only the
environment, workspace, and a trusted-caller timeout; its single public method is
`execute(command: str)`. The CLI remains help/version only. No agent inference loop is
implemented.

## Task ownership and repository preparation

The trusted caller opens **one environment per task**, prepares a repository, and
retains that same VM through successive Shell calls. Only `open_environment` owns the
SDK async context and VM teardown. Neither Workspace, Shell, nor repository preparation
creates, stops, or destroys a VM.

`workspace.py` prepares a clean committed trusted local Git repository in an
already-running environment. `git.py` owns tree snapshot construction and diff
collection. Its shared `create_archive` utility enumerates raw `ls-tree -rlz` records
and reads blobs through one `cat-file --batch` process; no `git archive` export
attributes or checkout filters are used. It preserves committed blob bytes, paths
(including long/non-ASCII/newline names), symlinks, and executable bits. A 50 MiB TAR
limit is checked before blob reads, while encoding, and after final padding.

The host source and `.git` are not mounted or copied. No history, hooks, remotes,
credentials, ignored/untracked artifacts, or resolved LFS objects are transferred.
Tracked files remain included even if ignored or marked `export-ignore`, and
`export-subst` literals are unchanged. Git inspection disables fsmonitor and optional
index writes, but is suitable only for **trusted Git configuration**. Dirty
index/worktree, non-ignored untracked files, missing HEAD, non-root paths, and
submodules are rejected.

Preparation requires the guest path `/workspace/repo` to be absent. An exclusive guest
mkdir refuses an existing target, including a second preparation in the same VM. The
host TAR is deleted as soon as SDK copy completes, including on failure. Extraction
preserves permissions; the guest TAR is removed after successful extraction. Guest Git
receives a new baseline with `git add --force
-A` (including tracked-but-ignored source files) and an allow-empty commit. Its full commit ID is recorded in the returned
Workspace outside the guest. A guest `refs/xi/baseline` ref pins the object during
ordinary amend/rebase and GC; moving/deleting that ref does not change the host ID.
Preparation failures may leave partial guest files; the caller still owns the VM and
decides when to leave the environment context. No rollback or arbitrary workspace
manager is implemented.

`collect_diff` validates the host-recorded preparation ID and checks that its commit
object still exists before staging additions/modifications/deletions in the guest index.
It compares to that ID, **not current HEAD**, so commits, branch switches, and
amendments do not erase task changes. `--no-replace-objects` avoids redirecting the
comparison via guest replacement refs. Missing baseline objects, Git failures, and
invalid patch UTF-8 are errors rather than empty successes. This is resilience to normal
Git use plus fail-closed checks, not an authenticated integrity guarantee for
arbitrarily corrupted guest Git metadata.

Each collection creates a private random guest directory and opens its patch with
O_EXCL/O_NOFOLLOW. A constant guest Python helper runs Git with argv and redirects
stdout to the held descriptor; no caller-provided string is interpolated into a shell.
After the bounded 5 MiB read, a finally path unlinks the patch and removes the
directory, including read/diff errors. A primary failure is preserved with a note if
cleanup also fails. An unreachable/invalid environment or process kill before
temporary-directory admission can leave guest artifacts until VM teardown. Simultaneous
reads use separate paths, but concurrent Git staging or workspace writes are not an
atomic snapshot and may fail on Git's index lock. No returned patch applies to the host
or grants approval to apply/push it.

## Sefia capability boundary

Only `Shell.execute` is intended for a future model-facing grant. The installed Sefia
0.6 public collector, invocation, and structured-data APIs are tested without inference:
they discover exactly one callable with only a `command` argument and serialize
`CommandResult` as exit code/stdout/stderr fields.

For a **future service**, the authoring shape is:

```python
from sefios import Tools, domain
from xi_core.shell import Shell

infer = domain("xi.coding.example").infer


class CodingService:
    _shell: Tools[Shell]

    def __init__(self, shell: Shell) -> None:
        self._shell = shell

    @infer
    async def code(self, task: str) -> str:
        """Inspect and modify code using the task shell."""
        ...
```

This service is a documentation example, not a production API in this PR. Never grant
`Tools[Environment]`: host transfer, arbitrary guest paths, read limits, image
selection, and lifecycle belong to trusted application code. No Files/Git/Memory tool or
custom registry is implemented. The existing paid LLM smoke test remains separate and
unchanged.

## Trust and limits

The VM is created with a unique UUID name, 2 CPUs, 1024 MiB, `Network.none()`, and no
supplied host mounts, environment variables, API keys, SSH agent, or Docker socket. The
host runtime may still need registry networking to acquire an image. `python:3.11` is an
unverified candidate, not a verified digest. The integration fixture needs python3, git,
tar, sh, mkdir, and rm.

Environment paths are guest paths; this low-level trusted capability does not confine
them to a workspace. Workspace supplies a cwd, **not a filesystem security boundary**.
Shell intentionally runs arbitrary `sh -c` commands inside the VM: it can `cd /` and
follow symlinks outside the workspace. No allowlist is claimed. A future Files tool
would need its own canonical-path/symlink policy; that would not confine arbitrary Shell
commands. VM isolation is distinct from those narrower tool permissions.

Environment.execute retains at most **1 MiB combined stdout/stderr** using
`exec_stream`. Nonzero exit codes are values; failed-spawn/missing terminal statuses and
output overflow are errors. One deadline covers stream admission and output (0 < timeout
<= 600 seconds). Consuming a terminal stream event before SDK wait loses its timeout
check, so deadlines are managed explicitly. Timeout, cancellation, overflow, or
incomplete streams request kill and wait for exit, discarding pending output with a
five-second cleanup budget. Failure to confirm exit is reported and the Environment
becomes unusable; context teardown remains necessary. An admission
deadline/cancellation/transport failure without a handle may have started a command
whose identity is unknown. No kill confirmation is invented: all later Environment
operations are refused and the caller must exit the SDK-owning context. If a late handle
returns after cancellation, it is killed and waited on rather than returning a
successful result past the deadline.

Environment.read returns **bytes**, defaulting to **1 MiB** and allowing a trusted
caller to select at most **5 MiB** (needed by diff collection). Overflow raises
`EnvironmentOperationError`; it does not return truncated data. UTF-8 decoding belongs
to callers. Command output retains replacement decoding for invalid UTF-8. These caps
bound retained buffers, not all native SDK memory, an incoming chunk, text allocation,
host Git metadata, or total process memory. Disk, host downloads, native cancellation
responsiveness, and total task lifetime are not fully bounded. Command cleanup can take
up to five additional seconds.

No VM ran here because `/dev/kvm` is absent. Actual boot, transfer, guest tools, network
denial, timeout/termination, and SDK teardown remain **unverified**. Creation
failure/cancellation and orphan recovery are not fully tested. This integration is not
security-audited and proves no VM-escape/side-channel claim.

Destroying the VM destroys workspace state. Sefia/glyff model-step replay does not
restore that filesystem in a new VM. Snapshots, resumption, persistent VMs, long-term
Memory, and autonomous recovery are not implemented.

## Development

Each member uses Hatchling and a src layout; root config owns Python 3.11, uv, Ruff,
strict Pyright, pytest, and coverage. Tests are grouped by Environment, Workspace,
Shell, and Git responsibility, with one shared temporary Git fixture. Ordinary CI
excludes paid `e2e` and real-VM `sandbox_e2e`; neither virtualization nor provider
credentials are needed for unit checks. CLI/workflows are unchanged.
