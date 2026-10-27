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

`xi_core.sandbox.open_repository()` copies a clean, committed, trusted local Git
repository into a temporary Microsandbox microVM for edits, commands, and diff
collection without LLM inference. It does not share the host source or apply
changes back, and is not part of the `xi` CLI. VM behavior is not yet verified
in this cloud environment, which lacks KVM. On a supported virtualization host:

```sh
uv run --locked pytest -m sandbox_e2e -vv
```

See [CONTRIBUTING.md](CONTRIBUTING.md#sandbox-e2e-opt-in-no-llm) for prerequisites
and limitations. Ordinary CI needs no virtualization.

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
