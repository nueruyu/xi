# Agent instructions

Read `CONTRIBUTING.md` for setup and commands and `docs/architecture.md` for
package boundaries.

- Preserve the dependency direction: `xi-cli -> xi-core`. Never import `xi_cli`
  from `xi_core`.
- Put agent logic in `xi-core`, presentation and command parsing in `xi-cli`.
- Prefer small, direct code over speculative abstractions or generalized frameworks.
- Do not reimplement Sefia's inference, tool dispatch, or durable execution.
- Verify changes with Ruff, Pyright, and pytest. Live LLM E2E is opt-in and must
  not be claimed as passed without a real provider run.
- Keep concept modeling skills minimal and task-specific. Do not leak evaluation
  answers or case-specific concepts into skill content. Separate skill, task,
  output contract, and deterministic grading. A live score is an observation,
  not permission to rewrite the gold answer or overfit the skill.
- The minimal coding service grants only `Tools[Shell]`; never expose
  `Environment`, VM lifecycle, or host-transfer operations to the model.
  Coding E2E must use both a real VM and a real provider; mocks are not a
  substitute for a passing integration run.
- Treat credentials and untrusted code execution as security-sensitive.
- Sandbox operations return diffs only: never mount or apply edits to the host
  checkout. Disable guest networking by default; only trusted callers may supply
  an explicit Microsandbox network policy. Keep host credentials out of the VM.
  Expose only Shell to models, never Environment or host-transfer operations.
  Workspace is a cwd, not filesystem confinement. Only open_environment owns
  the VM lifecycle; repository preparation must use an existing environment.
- Keep comments and docstrings concise. Explain non-obvious constraints, not
  syntax the reader can already see.
- Use English for code, docs, commit messages, PR titles, and PR descriptions.
