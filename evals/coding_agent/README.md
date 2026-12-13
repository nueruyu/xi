# Coding-agent evaluation — Harbor feasibility probe

Related: [#100](https://github.com/nueruyu/xi/issues/100). This is the first
integration spike, **not** an implementation of xi benchmark runs. The
deterministic probe is not xi, does not use an LLM, and must not be included
in a benchmark leaderboard.

## Run

On Linux with accessible KVM (or supported macOS virtualization), uv, registry
access, and a writable Microsandbox runtime directory, from the repository root:

```sh
bash evals/coding_agent/spike/run.sh
```

The command runs Harbor 0.28.0 in an isolated Python 3.12 environment with the
existing xi-sandbox package (Microsandbox 0.7.11). This avoids changing xi's
Python 3.11 dependency graph or lockfile. The isolated spike is excluded from
the root Python 3.11 Pyright configuration; root Ruff checks still apply.
Dependency resolution for the isolated probe is not fully locked.

Harbor starts two independent trials sequentially without model credentials:
a deterministic positive control and its built-in no-op negative control.
The positive control checks that verifier and solution scripts have not been
uploaded, writes a file in the initial working directory, closes and reopens
the named VM through the same SandboxManager API xi uses, and hands control
back to Harbor. Harbor uploads and executes the verifier, collects logs and
reads the actual reward. The verifier requires the correct file and a changed
Linux boot ID. The negative control must return 0, not an infrastructure
error. The launcher fails on a missing result, trial exception, or unexpected
reward. Trials have separate writable disks, no host mounts, no guest internet,
and a bounded transfer size. Harbor asks the adapter to delete its VM at the
end of each trial, including failures. Results remain in
`artifacts/harbor-spike/<id>/` (or a fresh directory given by `--output`).

## Upstream contracts and limits

The implementation targets the released [Harbor v0.28.0 environment
contract](https://github.com/harbor-framework/harbor/blob/v0.28.0/src/harbor/environments/base.py)
and [agent contract](https://github.com/harbor-framework/harbor/blob/v0.28.0/src/harbor/agents/base.py).
Harbor owns the job, trial, verifier execution and result format. The probe
uses a narrow environment adapter over xi-sandbox; it does not introduce
xi domain concepts, change Session/Run behavior, or expose VM management
to the model.

The synthetic task uses the prebuilt image declared by
[Terminal-Bench 2 cancel-async-tasks](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/cancel-async-tasks/task.toml).
Its Dockerfile uses Python 3.13 on Debian with WORKDIR /app. The probe
explicitly sets /app rather than assuming the VM honors image WORKDIR. The
published tag is mutable; the image digest has not been established here.
The synthetic instruction and verifier do not contain upstream solution
or test code.

The original task's verifier installs curl and uv and fetches pytest at
runtime; it declares internet access and a storage limit. Named xi sandboxes
currently expose only an HTTPS allowlist, not arbitrary public network
semantics or a task-specific disk quota. The adapter therefore rejects
non-offline policies, storage quotas, host mounts, non-root users, Docker
builds/Compose and unsupported resource settings instead of silently
claiming benchmark parity. It also does not establish image ENTRYPOINT,
service, non-root USER, or verifier isolation compatibility. Shared-guest
grading is suitable for this trusted probe only; a real agent could tamper
with guest executables or grading outputs. Hidden tests must remain outside
the agent environment until grading, and the verifier trust boundary must
be addressed before reporting benchmark scores.

The next steps are to obtain real positive/negative VM evidence, then
resolve the original task's verifier dependencies and resource/network
constraints without changing benchmark semantics. Only then connect the
normal xi Session/Run path and settle usage (including supporting inference).
Harbor's job/trial identity and xi's Session identity need an explicit
mapping; neither should own a second independent writable workspace.

## Verification status

This PR supplies a runnable real-VM probe; it does not claim that the
original Terminal-Bench task or xi execution passed. Check the Sandbox
Harbor probe CI logs and raw result artifacts for actual evidence.
