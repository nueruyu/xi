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
exit codes, stdout, and stderr; SDK transport and timeout exceptions propagate.
Setup and diff Git failures raise `WorkspaceError`.

The host validates a trusted local Git repository root, an existing committed
HEAD, a clean worktree/index (including non-ignored untracked files), and absence
of gitlinks. It disables fsmonitor and optional index writes for inspection,
then archives the resolved commit into a host temporary directory. A unique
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

The 50 MiB archive limit is checked after creation, not a host disk quota.
`git archive` honors `export-ignore` and `export-subst`: it need not equal the
host worktree byte-for-byte. It excludes ignored/untracked files, prior history,
and submodule contents, and does not resolve Git LFS pointers. Dirty worktrees,
submodules, LFS checkout, and arbitrary untrusted repositories are unsupported.

Filesystem path validation is lexical only; symlinks may traverse outside the
repository **within the guest**. This API must not be exposed to model-selected
paths until guest canonical-path/symlink enforcement is added and tested.
General command output and text reads are eager and not memory-bounded. Diff
retrieval is bounded, but generating a diff may consume guest disk. Per-command
timeouts (up to 600 seconds) do not bound total VM lifetime, output, disk usage,
or host downloads. Concurrent guest writers and cancellation during SDK creation
are not covered by the lifecycle tests. VM escape/side channels are not proven
absent, and this integration has not been security-audited.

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
