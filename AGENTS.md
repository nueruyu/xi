# Agent instructions

Read `CONTRIBUTING.md` for setup and commands and `docs/architecture.md` for
package boundaries.

- `apps/xi` owns the Python application. Keep domain and application logic
  independent of presentation and composition; wire concrete adapters in
  `xi.composition`. The CLI uses HTTP and must not depend on the API runtime.
- `xi-git` and `xi-sandbox` do not depend on another xi package.
  `xi-github` may use `xi-git`. Keep reusable xi workbench adapters in `xi.infrastructure`.
- In the feature layers listed in `.xi/repository.toml`, group code into feature folders
  or adapter folders. Import from the folder's `__init__.py` or `index.ts`
  outside that folder. Register additional public entry points in `.xi/repository.toml`.
- Keep agent execution and live tool management in `packages/agent`. SDK imports
  belong in its internal `_pydantic` adapter; xi owns durable history, workspace
  operations and original tool outputs. Expose events and exceptions through
  their modules, and tool definitions as ordinary functions.
- Keep external library dependencies in adapters unless the layer's
  external dependency allowlist explicitly permits them. Standard-library imports are
  always allowed. Do not widen an allowlist just to avoid introducing a port.
- Keep application features independent. The forbidden dependency rules in
  `.xi/repository.toml` declare explicit exceptions; prefer the owning feature
  or shared application contracts over adding new exceptions.
- In TypeScript, use filenames without leading underscores.
- In xi-web, keep TanStack Query imports, options, and cache operations in
  `application/queries`. Application feature hooks consume its operations and
  expose intent-specific data and actions, not TanStack Query results.
  Presentation must not import `application/queries` directly.
  The composition root sets up the query provider.
- In xi-web, use ordinary functions for calculations, decisions, transformations,
  and application operations that do not need React. Use hooks only for React
  state, subscriptions, or lifecycle integration; application hooks are allowed.
  Place domain rules in `domain`, generic utilities in `lib`, UI state and
  formatting in `presentation`, and browser adapters in `infrastructure`.
  Domain and lib must not depend on React. Keep lib independent of xi features.
- In coding-agent-ui, separate generic UI and text utilities in `src/ui`
  from agent-specific views in `src/agent`. The generic UI must not depend on
  agent views. Import from feature entry points across feature boundaries and
  keep the root package exports for consumers, not internal dependencies.
  Test the library's own interaction behavior independently of xi-web.
  Prefer Node and jsdom tests; reserve browser tests for real layout, browser
  APIs and cross-feature behavior. Avoid duplicating lower-level checks in E2E.
- Name application operations by their intent and result, not their underlying
  technology. Distinguish a read plan from a read, a search index from an
  archive, and a searcher from its Worker implementation. Use domain terms
  consistently across layers and name predicates as predicates.
- In xi-web, compose pages from meaningful feature components and shared
  controls in `coding-agent-ui`. Keep feature-specific state and domain terms
  out of that package. Use shared layout, form, disclosure, notice, and status
  components instead of repeating markup or styling them per page. Express
  visual variations through semantic variants and a common spacing scale.
  Keep visual layout and styling in the UI package; xi-web provides theme
  tokens and composes semantic components. Do not expose className or style
  on public UI controls. Declare appearance-free props directly, and prefer
  existing primitives with semantic variants over wrappers that only restyle
  them. Export components only when they represent a useful consumer-facing
  concept. Use named layout props for dynamic dimensions and
  keep application-owned actions and data separate from reusable agent views.
- In Python, prefix implementation modules with `_` when their public symbols
  are exported from the package's `__init__.py`. Leave names unprefixed for
  modules that callers import directly.
- Group Python use cases under each feature's `_use_cases/` package. Export
  them through the feature's `__init__.py`. Each use case exposes only one
  public operation, `execute`. Keep helper methods private; split independent
  operations into separate use cases.
- Name classes in application `_dto.py` files with the `Request`, `Response`,
  or `DTO` suffix. Define layer exceptions in `exceptions.py`.
- Give each use case, aggregate, and repository contract or implementation
  its own file. Plain data models may share a file. Use value objects for domain IDs.
- Use the `Repository` suffix for repository contracts and implementations,
  such as `SqliteSessionRepository`. Do not abbreviate the responsibility or
  replace the suffix with a plural entity name.
- Name behavioral objects by the role they perform, not as though they were
  data or the operation itself. Names should make the responsibility clear.
- Before introducing a new concept, check whether existing concepts can serve
  the purpose. Explain the proposed concept, its responsibility, and why the
  existing concepts are insufficient, and obtain the user's approval before
  implementing it.
- Use SQLAlchemy Core expressions and the shared xi-db table definitions for
  repository and query-service operations. Use Alembic operations for schema
  changes and revision-local Core expressions for data migrations. Keep
  historical revisions independent of the current application schema.
  Reserve raw SQL for unsupported or materially clearer database-specific
  operations, such as SQLite triggers and PRAGMA statements.
- Use named constants for limits, timeouts, and application-specific protocol
  values whose meaning is not evident at the point of use. Share a constant
  when multiple components enforce the same rule.
- When variants share the same flow, define their differences in one table or
  configuration and process them uniformly. Keep genuinely different behaviors
  explicit. The configuration can live in code.
- Prefer small, direct code over speculative abstractions. Do not reimplement
  Pydantic AI's coding-agent loop or change the Sefia-based concept benchmark
  to migrate the coding agent.
- Never expose VM lifecycle, host-transfer operations, or GitHub credentials
  to the model. Model shell commands run only inside Microsandbox. Use the resolved HTTPS allowlist for workbench VMs and disable networking
  by default in standalone environments. A working directory is not VM confinement.
- Host GitHub operations must use an explicit publication grant, the session
  repository and branch, and the server's Git authentication. Never mount or
  apply edits to the host checkout. Use Git bundles at the VM boundary.
- Inject services, repositories, gateways, strategies, and other collaborators
  as explicitly typed objects, not as Callable aliases, bound methods, lambdas,
  or partial functions. This applies even to single-operation dependencies.
  Define Python application ports as ABCs with explicit implementations.
  Reserve callable parameters for genuine callbacks such as event handlers,
  observers, and lifecycle notifications. Do not use callbacks as a substitute
  for service dependencies. Direct calls to ordinary functions remain fine.
- Group each package's tests by scope, such as `tests/unit`,
  `tests/integration`, and `tests/e2e`. Keep shared fixtures at the common test root.
  Prefer unit tests for logic that can be verified without real infrastructure.
  Use integration tests for interactions requiring actual storage, adapters, or
  cross-component behavior. Do not repeat unit-level checks at higher scopes.
- Verify Ruff, Pyright, pytest, and the applicable web checks. Live coding E2E
  requires both a real VM and a real provider. Mocks do not count as a pass.
- Keep concept modeling skills minimal and task-specific. Do not leak case
  answers into skills. A live score is not permission to overfit the benchmark.
- Keep comments and docstrings concise. Write repository content, including
  UI copy, tests and evaluation prompts, in English. Use escapes for Unicode
  examples needed to preserve behavior. Write commits and PRs in English.
