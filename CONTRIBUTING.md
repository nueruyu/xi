# Contributing

Requires Python 3.11+ and uv. Run commands from the repository root; there is one
virtual workspace, root `.venv`, and committed `uv.lock` for both packages.
CI uses Python 3.11 and uv 0.12.23.

```sh
uv sync --all-packages --dev --locked
uv run --package xi-cli xi --help
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked ruff format .
uv run --locked pyright
uv run --locked pytest
uv run --locked pytest --cov=xi_cli --cov=xi_core --cov-branch --cov-report=term-missing:skip-covered --cov-report=xml
uv build --package xi-core
uv build --package xi-cli
```

For dependency changes, update the appropriate manifest, run `uv lock`, sync,
and commit the root lockfile. Sefia uses the compatible released 0.6 series from
PyPI, not a Git checkout. Both packages include `py.typed` for strict type checking
of their installed imports. There is no coverage-percentage gate yet.

## Live E2E (opt-in)

Use a separate low-budget, revocable provider test key. Copy `.env.example` to
`.env`, set `OPENAI_API_KEY`, and optionally override `XI_E2E_MODEL` (default:
`gpt-4o-mini`). Never put secrets in commits, logs, test snapshots, or PR text.

```sh
uv run --locked --env-file .env pytest -m e2e
```

This is a real, paid Sefia + LiteLLM tool-call round trip, bounded to eight
inference steps. Without a key the selected test fails clearly. Default pytest
excludes E2E, including in ordinary CI. A successful unit run does not establish
that live inference works.

For the manual **LLM E2E** workflow:

1. An owner configures `XI_E2E_OPENAI_API_KEY` in GitHub repository Actions secrets.
2. Merge the workflow into default `main` before trying to dispatch it through
   GitHub Actions. Bootstrap PR creation does not trigger this workflow.
3. Dispatch only on a reviewed, trusted branch. Review workflows, dependencies,
   and tests first: checked-out code can read the key even on GitHub-hosted runners.
4. Inspect the actual workflow result before reporting E2E success.

The provider key is scoped only to the live smoke-test step, which also checks
that it is present. Checkout, setup, and dependency installation receive no
provider key. The test uses `uv run --locked --no-sync` after the dedicated sync
step so dependency installation does not run with the key present.

Environment-secret protection can be added later if the repository plan supports
it; this setup assumes neither required reviewers nor private-repo environment
protection. No `pull_request_target` workflow exposes the secret to PR code.

## Conventions

Keep the CLI thin and put future coding behavior in `xi-core`. Follow
[docs/architecture.md](docs/architecture.md). Prefer direct code, concise comments,
and actual use cases over speculative interfaces. Write code, docs, commits,
and PR text in English. Update documentation when behavior changes.

## CI action versions

External actions are pinned by full commit SHA verified against upstream release
tags: checkout v7, setup-uv v10.3.2, and upload-artifact v7.0.2. Both setup-uv and
upload-artifact use Node.js 24. uv itself remains pinned to 0.12.23, and CI
installs from the committed lockfile.
