# Architecture

```text
User / shell
     |
     v
xi command (distribution: xi-cli; module: xi_cli)
     |
     v
xi-core (module: xi_core; future reusable coding behavior)
     |
     v
Sefia / sefios (inference, tools, sessions, replay)
```

This diagram is the package dependency direction: `xi-cli -> xi-core -> sefios`.
It does not represent a running agent pipeline. The CLI declares a dependency on
`xi-core` but currently needs no core runtime calls. Core must never import CLI
code. There is no top-level source package or third root distribution.

`apps/xi-cli` implements only help and version using argparse; invoking `xi`
without arguments prints help. Both the `xi` console script and `python -m xi_cli`
use the same entry point. `packages/xi-core` is an importable package with no agent
runtime or public agent interfaces yet.

Core declares the released `sefios[litellm]>=0.6.0,<0.7.0` dependency. The test-only
live scenario defines an inference function and a lookup tool, opens a
`SessionScope` session, and checks that the actual tool executed and its return
value was used by the model. It uses the verified released `domain(...).infer`,
`Tools`, and `SessionScope.session(session_id=...)` APIs without compatibility
shims. Only explicit `pytest -m e2e` runs it.

There is no production inference, persistence, worker, tool framework, GitHub
integration, or autonomous PR functionality. Sefia owns inference, tool dispatch,
and durable execution; xi does not duplicate them. The next implementation step
is a real coding-agent use case, not more scaffolding.

Each member uses Hatchling and a `src/` layout. Root configuration owns pytest,
Ruff, strict Pyright, coverage, the Python 3.11 pin, and the shared uv lockfile.
Tests live alongside their owning member without test-package `__init__.py`
files. VS Code uses the root environment and the same pytest directories; tool
policy stays in `pyproject.toml`.
