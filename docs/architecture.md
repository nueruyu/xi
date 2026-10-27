# Architecture

```text
xi-cli (unchanged help/version entry point)
    -> xi-core / RepositorySandbox / open_repository()
        -> Microsandbox Python SDK (VM lifecycle, exec, guest filesystem)
    -> xi-core's Sefia/sefios dependency (no agent inference workflow yet)
```

Dependency direction remains `xi-cli -> xi-core`; core never imports CLI code.
The diagram describes ownership, not an active CLI agent pipeline. `xi` and
`python -m xi_cli` still provide only help/version, or help when called with no
arguments. There is no sandbox CLI command or agent abstraction.

## Concrete repository workspace

`xi_core.sandbox.open_repository(repo: Path)` creates one temporary microVM using
Microsandbox **0.7.11**. The yielded `RepositorySandbox` supports argument-vector
`run`, UTF-8 `read_text`/`write_text`, and `diff`. `CommandResult` preserves nonzero
exit codes, stdout, and stderr. SDK transport exceptions propagate; command
deadlines raise `ExecTimeoutError`.
Setup and diff Git failures raise `WorkspaceError`.

The host validates a trusted local Git repository root, an existing committed
HEAD, a clean worktree/index (including non-ignored untracked files), and absence
of gitlinks. It disables fsmonitor and optional index writes for inspection,
then enumerates the resolved commit with NUL-delimited `git ls-tree -rlz` and
reads its raw blobs with `git cat-file blob`. A TAR is built directly from those
objects, preserving paths (including long/non-UTF-8 names), binary content,
symlink targets, and Git's executable bit. Neither export attributes nor checkout
filters rewrite or omit content. This is a Git-tree snapshot, not a release
archive or a copy of filtered worktree bytes. A unique
`xi-<uuid>` VM receives only that TAR via SDK file copy; the host checkout is
never mounted. No `.git` history or configured remotes enter the guest.

Inside the guest, the archive is extracted into `/workspace/repo`, and a fresh
Git repository with an independent baseline is created. An empty exported tree
is valid; the baseline also tracks exported files that match ignore rules.
Commands use argv with that fixed cwd; a shell requires an explicit
`sh -c` call. `diff()` stages added, modified, and deleted non-ignored files in
the guest index, writes `git diff --cached --binary HEAD` to a guest temporary
file using a constant shell command, and reads at most 5 MiB through the SDK's
file stream. No guest files are extracted onto the host; only a patch string is
returned. Non-UTF-8 patches fail clearly rather than corrupting bytes.

The SDK async context owns VM teardown, including when body/setup commands fail;
the host temporary directory owns archive cleanup, including VM creation failure.
The real lifecycle tests check the invocation's unique name no longer exists
following success and a raised body exception. They never replace or remove a
hardcoded sandbox. Creation failure before entering the SDK context may require
upstream orphan inspection; this has not been exercised on available hardware.

## Trust and limits

There are two separate domains:

- The **trusted host** runs Git inspection/archive and the Microsandbox SDK. It
  does not run project checkout scripts, builds, or tests. This is not a secure
  scanner for attacker-controlled Git configuration; only trusted local repos
  may enter this API.
- The **guest VM** runs project code/tests and guest Git operations. It receives
  `Network.none()`, 2 CPUs, 1024 MiB memory, no host mounts, and no supplied host
  environment, credentials, secrets, SSH agent, or Docker socket. The host SDK
  may still need network access for OCI image acquisition.

`python:3.11` is the candidate image, not a verified image contract or pinned
digest. Real E2E checks `python3`, `git`, `tar`, and `sh` and fails if unavailable.
No VM ran in this cloud environment because `/dev/kvm` is absent. Consequently
actual guest isolation, transfer, tool availability, timeouts, and teardown are
**not verified** here. The opt-in tests cover them on supported hardware; unit
mocks prove only host logic and SDK call handling.

The 50 MiB TAR limit checks blob sizes before reading and encoded size while
writing (including a final padding check); it is not a host disk quota. Snapshot
creation runs one blob read per tracked file and is intended for small repos.
It omits untracked files and history, includes tracked files even if ignored or
marked `export-ignore`, leaves `export-subst` literals intact, and does not
resolve Git LFS pointers. Dirty worktrees, submodules, LFS checkout, and arbitrary
untrusted repositories are unsupported.

Filesystem path validation is lexical only; symlinks may traverse outside the
repository **within the guest**. This API must not be exposed to model-selected
paths until guest canonical-path/symlink enforcement is added and tested.
Command output uses `exec_stream` with a **combined 1 MiB stdout/stderr byte
limit**. Text file reads use `read_stream` capped at **1 MiB**; diff reads remain
capped at **5 MiB**. Exceeding a limit raises `WorkspaceError` instead of returning
truncated results. UTF-8 file decoding is strict; command output uses replacement
characters for invalid UTF-8, matching the SDK text-output convention. Chunks
are accumulated as bytes so a multibyte character can cross chunk boundaries.

After stream admission, xi owns the per-command deadline using `asyncio.timeout`
(up to 600 seconds). In SDK 0.7.11, consuming an EXITED event then calling `wait`
loses the SDK's terminal timeout check, so run does not combine a native timeout
with an already-consumed stream. On timeout, output overflow, cancellation, or
incomplete stream, xi requests SIGKILL via that execution handle and uses SDK
`wait` to discard remaining output and confirm exit, with a five-second cleanup
budget. If kill reports an error (including an already-closed execution), wait
must still confirm exit. Failure to confirm termination raises `WorkspaceError`;
VM context teardown remains necessary. Failed-spawn events are errors rather
than fabricated exit statuses.

These bound xi's retained buffers; native SDK buffers, one incoming chunk, text
decoding, and trusted-host Git metadata also consume memory. This is not a total
process memory quota. Diff generation can consume guest disk, and stream
admission, total VM lifetime, guest disk, and host downloads are not bounded by
the command deadline. Concurrent guest writers and cancellation during SDK
creation are not covered by lifecycle tests. VM escape/side channels are not
proven absent, and this integration has not been security-audited.

## Existing inference and development foundation

Core retains released `sefios[litellm]>=0.6.0,<0.7.0`. The existing test-only paid
LLM smoke scenario still checks real tool dispatch and the returned sentinel;
it is selected with `-m e2e`. No new prompts, inference calls, or model-visible
tools are introduced for repository operations.

Each member uses Hatchling and a `src/` layout. Root configuration owns Python
3.11, the uv lock, Ruff, strict Pyright, pytest, and coverage. Tests live with
their owning member. Only core tests may inspect module-private helpers; source
remains under strict typing. Ordinary CI excludes both E2E markers and needs
neither virtualization nor API keys. VS Code uses the root environment.
