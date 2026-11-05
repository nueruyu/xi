# xi

xi is an early-stage coding-agent project. This repository currently provides
its Python monorepo foundation, command-line entry point, and a core isolated
repository workspace; agent-driven coding tasks are not implemented yet.

## Packages

- `apps/xi-cli` — CLI application (`xi-cli` distribution, `xi_cli` module); installed command: `xi`.
- `packages/xi-core` — core package (`xi-core` distribution, `xi_core` module), reserved for agent functionality built on Sefia.

## Setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). The initial development
interpreter is Python 3.11. Run all commands from the repository root.

```sh
uv sync --all-packages --dev --locked
uv run --package xi-cli xi --help
uv run --package xi-cli xi --version
uv run --package xi-cli python -m xi_cli --help
```

With no arguments, `xi` prints help. There are no coding or chat commands yet.

## Quality checks

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
uv run --locked pytest
```

## Isolated repository workspace

The trusted caller owns one Microsandbox environment per task, prepares a clean,
committed local repository, and uses a Shell capability inside that same VM:

```python
from pathlib import Path
from xi_core.environment import open_environment
from xi_core.git import collect_diff, prepare_repository
from xi_core.shell import Shell, ShellResult


async def check_repository(
    source: Path, image: str, command: str
) -> tuple[ShellResult, bytes]:
    async with open_environment(image=image) as environment:
        repository, base_commit = await prepare_repository(
            environment, source, path="/workspace/project"
        )
        shell = Shell(environment, repository.workspace)
        result = await shell.execute(command)
        patch = await collect_diff(environment, repository, base_commit=base_commit)
        return result, patch
```

This does not infer a coding task, share host source mounts, apply the patch,
or add a CLI command. Workspace is a cwd, not a security boundary: Shell may
access other paths **inside the VM**. Expose only Shell, not Environment, to a
future model. Workspace state is lost when the environment is destroyed;
VM snapshots/resumption are not implemented. Changes are compared against the
explicitly supplied base commit even if Shell commits them; missing comparison
metadata fails clearly instead of returning an empty patch. Collection preserves the guest index
and its staging state. Environment output and patches are bytes; Shell decodes
text for Sefia with UTF-8 replacement. Guest Python is not required by the core
operations. Select an image with Git, the documented preparation tools, and your
project toolchain. Trusted callers can set CPUs, memory (MiB), and a Microsandbox
network policy; networking is disabled by default. See the
[policy example](docs/architecture.md#environment-configuration) for selective access.

VM behavior is not verified here because KVM is unavailable. On supported hardware:

```sh
uv run --locked pytest -m sandbox_e2e -vv
```

See [CONTRIBUTING.md](CONTRIBUTING.md#sandbox-e2e-opt-in-no-llm) for prerequisites
and limits. Ordinary CI needs no virtualization.

## Minimal coding inference

`xi_core.coding.CodingService` is a single Sefia inference service with the
existing `Shell` capability. It does not create a VM or alter host files.

The opt-in coding E2E starts a real Microsandbox VM, asks a real model to create
`calculator.py`, independently executes the generated code, checks a Git diff,
and verifies the host checkout was unchanged.

```sh
uv run --locked --env-file .env pytest -m coding_e2e -q
```

The local test needs a supported virtualization host and `OPENAI_API_KEY`.
The existing manual **LLM E2E** GitHub Actions workflow runs both the prior
provider smoke and a separate VM + coding job. Do not dispatch it on unreviewed
code; test code on the runner can read the dedicated provider secret.

## Inference design evaluation (opt-in)

This experiment compares **new Python designs** generated with and without the
unchanged [Concept Extraction and Integration Skill](packages/xi-core/src/xi_core/skills/concept_selection.md).

The single Japanese task in
[evals/concept_modeling/cases/inference_refactoring/problem.md](evals/concept_modeling/cases/inference_refactoring/problem.md)
shows an existing `@infer` loop and asks how the model would design and
implement the same mechanism **from scratch**, without migration, compatibility,
or implementation-cost constraints. The response must include Python code for
the major components and an explanation. No specific naming or abstraction
issues are revealed in the task.

The independent judge checks the **new code**, not just criticisms of the old
implementation, using four private qualitative criteria. They evaluate the
per-invocation orchestration role, the abstraction for obtaining the next
inference action, the meaning of a step result, and the coherence of the
resulting code. Specific replacement names, class counts, and unrelated
infrastructure are not required. The judge receives neither the Skill nor the
condition label, while the generator never sees the private criteria.
Uncertain judgments yield score bounds rather than a precise score.

The default is five independent repetitions for each condition (10 generation
and 10 judge calls). The generator is gpt-6-luna without reasoning; the judge
is openai/gpt-6.1-sol with medium reasoning. Full proposed code, justifications,
judgments, and hashes are stored in the report.

~~~sh
uv run --locked --env-file .env python -m evals.concept_modeling.run \
  --repeats 5 --output artifacts/concept-eval.json
~~~

The manual **LLM E2E** workflow uploads `concept-eval-report`. Ordinary CI
does not call a provider. This revised task and rubric form a **new benchmark**
and must not be compared numerically with earlier refactoring or six-case runs.
Judge calibration remains necessary, especially for naming preferences.

Read [the concept-evaluation principles](docs/concept-evaluation-principles.md)
before designing new cases or interpreting a score. The current metric is
**criterion coverage**, not calibrated conceptual design quality.

See [CONTRIBUTING.md](CONTRIBUTING.md#concept-eval-opt-in).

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
