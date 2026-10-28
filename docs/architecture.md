# Architecture

```text
xi-cli (unchanged help/version entry point) -> xi-core

Trusted task caller
    open_environment(image=..., ...) -> Environment -> Microsandbox 0.7.11
        prepare_repository(environment, source, path=...) -> (GitRepository, base_commit)
        Shell(environment, repository.workspace).execute(command) -> ShellResult (text)
        collect_diff(environment, repository, base_commit=...) -> patch bytes
```

`Environment` is a concrete Microsandbox capability for argv execution and binary
filesystem operations. It knows nothing about Git, repositories, Sefia, or LLMs.
`Workspace` is a frozen path value with no Git state, VM handle, or lifecycle.
`git.py` owns `GitRepository(workspace)`, preparation, snapshot construction,
collection, and `GitError`. `Shell` owns an Environment,
Workspace, and trusted-caller timeout; its only public method is
`execute(command: str)`. The CLI remains help/version only; there is no agent loop.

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
)
from xi_core.environment import open_environment

registry_network = Network(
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
    )
)


# Use a reviewed image containing the project toolchain and preparation tools.
async def run_task(image: str) -> None:
    async with open_environment(
        image=image, cpus=4, memory=2048, network=registry_network
    ) as environment:
        result = await environment.execute(["git", "--version"])
        assert result.exit_code == 0
```

NetworkPolicy's default egress is deny. Additional registries, redirects, or
artifact hosts require explicit policy entries. xi passes the policy to the SDK;
actual network enforcement still needs real VM validation. The default E2E
fixture keeps networking disabled. No host mounts, environment variables,
credentials, SSH agent, or Docker socket are supplied to the VM. The host runtime
may need its own registry access to acquire images, independently of guest policy.

## Task ownership and repository preparation

The trusted caller opens one environment per task and retains it through all
operations. Only `open_environment` owns the SDK async context and VM teardown.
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
directly through Environment's bounded command stream. The returned patch is
**bytes**, preserving non-UTF-8 text as well as Git binary patches. No patch
file, guest Python helper, or separate file read is used. The baseline is a
positional argument, never interpolated into shell source.

A shell trap removes the private index directory on normal exit and Git failure.
Forced termination or unknown admission can leave temporary files until VM
teardown. Concurrent collections use separate indexes; concurrent repository
writers are not an atomic snapshot. No returned patch is applied to the host.

## Sefia capability boundary

Environment returns `CommandResult(exit_code, stdout: bytes, stderr: bytes)`.
Shell alone converts stdout/stderr using UTF-8 with replacement and returns
`ShellResult(exit_code, stdout: str, stderr: str)`. Sefia's released public tool
collector, invocation, and structured-data APIs verify exactly one Shell method
with only a `command` parameter and a structured text result, without inference.

A future service can grant `Tools[Shell]`. Never grant `Tools[Environment]`:
image/network/resource settings, transfer, arbitrary guest paths, output limits,
and lifecycle are trusted caller capabilities. No Files/Git/Memory model tool,
custom registry, or production service is implemented. The existing paid LLM
smoke test is separate and unchanged.

Workspace supplies cwd, not confinement. Shell intentionally executes arbitrary
`sh -c` commands in the VM, including changing directories and following links.
A future Files tool would need its own path policy; that would not restrict
arbitrary shell commands. VM isolation is a separate boundary.

## Trust and limits

Environment.execute uses `exec_stream` and retains at most 1 MiB combined
stdout/stderr by default. Trusted callers may choose 1 byte through 5 MiB;
Git collection uses 5 MiB. Nonzero exit codes are values. Failed spawn, missing
terminal status, and overflow raise errors instead of returning truncated output.
Environment.read also returns bytes, default 1 MiB with maximum 5 MiB.

One deadline covers admission and output (0 < timeout <= 600 seconds).
Timeout, cancellation, overflow, or incomplete streams request kill and wait for
exit, discarding pending output with a separate five-second cleanup budget.
Failure to confirm exit invalidates the Environment. Admission failure without
a handle may leave an unidentified guest command; all subsequent operations are
refused and the caller must exit the SDK context. Late handles are killed and
waited on rather than returning success after the deadline.

These caps bound retained buffers, not all native SDK memory, incoming chunks,
host Git metadata, or total process memory. Disk, image downloads, native
cancellation responsiveness, and total task lifetime are not fully bounded.
Creation failure/cancellation and orphan recovery are not fully tested.

No VM ran here because `/dev/kvm` is absent. Boot, transfer, image tools, network
policy enforcement, timeouts/termination, and actual SDK teardown remain
unverified. Mocked SDK tests and trusted local Git tests do not validate those
properties. This integration has not been security-audited.

VM destruction loses workspace state. Sefia/glyff replay does not restore that
filesystem. Snapshots, resumption, persistent VMs, long-term Memory, and autonomous
recovery are not implemented.

## Development

Each member uses Hatchling and a src layout; root config owns Python 3.11, uv,
Ruff, strict Pyright, pytest, and coverage. Tests follow the module boundaries,
with one shared temporary Git fixture. Ordinary CI excludes paid `e2e` and
real-VM `sandbox_e2e`; neither credentials nor virtualization are needed for unit
checks. CLI, workflows, manifests, and lockfile are unchanged by this revision.
