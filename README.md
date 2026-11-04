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

## Conceptual boundary review evaluation (opt-in)

This experiment compares whether the reusable
[Concept Extraction and Integration Skill](packages/xi-core/src/xi_core/skills/concept_selection.md)
improves conceptual design reviews, rather than just producing a complete list
of concepts from stakeholder requirements.

Six Japanese cases in [evals/concept_modeling/cases](evals/concept_modeling/cases)
present business requirements and a proposed Python design. Four designs have
subtle conceptual errors (effective decision vs review attempt, invoice vs PDF,
order identity across states, and order vs shipment); two are valid (transaction
roles of one party, Runtime composing services and repositories).

Both conditions review **the same code and requirements**: baseline has no Skill;
skill_v6 receives the unchanged, general-purpose Skill. Neither sees a list
of expected defects, the case validity label, or private grading criteria.
The answer is free text and may find a design correct, incorrect, or
underdetermined; splitting classes is not automatically desirable.

Each case has four private criteria in its own criteria.md. A fresh, independent
LLM session grades every generated review using the case-specific criteria
and a common [judge prompt](evals/concept_modeling/judge.md), with quoted evidence.
The judge does not see the Skill or experiment condition. Deterministic grading
checks every criterion once and reports missing, contradicted, and uncertain
judgments without treating uncertainties as definite failures.

For a low-cost initial trial, the default is **one run per case and condition**:
12 generation and 12 judge API calls. Increase --repeats to 5 for
60 generation and 60 judge calls after inspecting and calibrating the rubric.
Generation defaults to gpt-6-luna (reasoning_effort="none"); judgment uses
openai/gpt-6.1-sol (reasoning_effort="medium"). Both can be overridden independently.

~~~sh
uv run --locked --env-file .env python -m evals.concept_modeling.run \
  --repeats 1 --output artifacts/concept-eval.json
~~~

The manual **LLM E2E** workflow uploads concept-eval-report with the complete
answers and judgments, per-case and per-category scores (flawed/valid),
aggregate score differences, and hashes of every prompt/criterion and Skill.
Ordinary CI does not call a provider. This is a new benchmark: its scores
are not comparable with previous theater-props concept extraction scores.
LLM-judge calibration and more varied cases are needed before drawing strong
conclusions from any small performance difference.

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
