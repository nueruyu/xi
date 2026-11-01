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

## Concept modeling evaluation (v6)

This opt-in evaluation asks a real model to select the necessary concepts
for six incident-response use cases, whether used for reading, decision-making,
or updating information, and classify their roles:
`managed_entity`, `entity_reference`, `entity_snapshot`, or `value`. The problem
and the reusable Skill v3 are English Markdown resources, not Python prompts.
The evaluation compares three conditions with three independent runs each:
baseline (no Skill), Skill v3, and Skill v3 with a preceding operation-analysis
step. The first two use exactly the same rendered problem, candidate order,
output schema, model, and session settings. The third asks the same model to elaborate the concrete operations for each
use case, with the information each operation reads and changes. It uses the
independent, packaged Operation Elaboration Skill and only the application scope
and use cases, not candidate names or the Concept Selection Skill. It then
supplies the generated breakdown alongside the original problem and Concept
Selection Skill v3 in a fresh, separate session. The breakdown is not authoritative
over the original requirements.
The case is change-oriented; the Skill is not restricted to changes.
The problem specifies which information this application uses from external
systems and which external responsibilities are outside its scope. In particular,
the application examines monitoring reports but does not handle staff notifications.

There are 32 explicitly defined candidate meanings in
`evals/concept_modeling/candidates.md`. The oracle has six required concepts
and 26 excluded candidates, with no optional or unscored candidates.
Selection F1 measures concept coverage and redundancy; conditional kind accuracy
measures roles among selected required meanings. **Joint F1** is the primary
score and includes both selection and classification errors. Every selected candidate counts toward scoring. This oracle excludes
`restoration_record` as an unnecessary wrapper for this task, not as a general
rule about record concepts.

```sh
uv run --locked --env-file .env python -m evals.concept_modeling.run \
  --repeats 3 --output artifacts/concept-eval.json
```

The existing manual **LLM E2E** workflow runs all three conditions and uploads
`concept-eval-report`. JSON includes every selection and its explanation,
the model-generated operations and their `reads` and `changes` for the
two-stage condition, diagnostics, per-condition averages, and comparisons of
Joint F1. It also records SHA-256 hashes of the original task, both Skills,
operation-analysis task, and each augmented task. The operation breakdown and
explanations are not scored. There are
four provider inferences per repetition (one baseline, one Skill v3, and two
two-stage), so the three-repetition run makes twelve inference calls. No tools,
VM, code generator, or LLM judge are used. A single case and three repetitions
do not establish generalizable improvement.

See [CONTRIBUTING.md](CONTRIBUTING.md#concept-eval-v6-opt-in)
and [the evaluation oracle](evals/concept_modeling/gold_rationale.md).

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
