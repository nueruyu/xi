# Agent instructions

Follow [CONTRIBUTING.md](CONTRIBUTING.md) for development and verification,
[architecture](docs/architecture.md) for responsibilities and package boundaries,
and [.xi/repository.toml](.xi/repository.toml) for enforced rules.

## Design

- Reuse existing concepts. Before introducing a new one, explain its
  responsibility and necessity and obtain the user's approval.
- Keep each class, including concrete implementations, focused on one
  responsibility. Implement multiple interfaces only when justified.
- Name concepts by their actual role. Implementation names must retain the full
  name of their interface or base class (e.g. `SqliteSessionRepository` for
  `SessionRepository`). Do not abbreviate roles or name behavioral objects as data.
  Use consistent domain terms, intent-oriented operation names, and predicate names.
- Keep code direct. Use named constants for non-obvious limits and protocol values.
  Centralize variation in data or configuration when behavior shares a common flow.
- Inject explicitly typed objects, not bound methods, lambdas, or Callable
  substitutes for dependencies. Python application ports are ABCs with explicit
  implementations. Callables are for genuine callbacks; ordinary functions can
  be called directly.

## Architecture and organization

- Keep domain and application independent of outer layers, features independent
  of each other, and external dependencies in adapters unless explicitly allowed.
  Do not weaken dependency rules to avoid defining a port. Wire adapters in composition.
- Use feature entry points for cross-feature imports; register additional public
  entry points in the repository policy. Follow package boundaries, including
  `agent` owning execution and live tools, its internal SDK adapter, and xi owning
  durable history and workspace operations. Do not reimplement the SDK agent loop.
- Give each use case, aggregate, repository contract, and repository implementation
  its own file. Keep Python use cases in `_use_cases/` and export through the feature
  facade. Their only public operation is `execute`; helpers are private.
- Use value objects for domain IDs, `Request`/`Response`/`DTO` suffixes in
  `_dto.py`, and `exceptions.py` for layer exceptions. Prefix Python implementation
  modules with `_` when re-exported; directly imported modules and TypeScript
  filenames have no leading underscore.
- Use SQLAlchemy Core with shared xi-db tables, Alembic for schema changes, and
  revision-local Core for data migrations. Raw SQL is for unsupported or
  materially clearer database-specific operations. Keep historical revisions
  independent of current schema definitions.

## Web

- Keep TanStack Query operations in `application/queries`; feature hooks expose
  intent-specific data and actions, not query results. Presentation must not
  import queries directly. Use hooks only for React state, subscriptions, and
  lifecycle; keep calculations and application logic in ordinary functions.
  Domain and lib are React-free; lib is feature-independent.
- Compose xi-web from feature components and shared `coding-agent-ui` primitives.
  The library owns appearance, semantic variants, spacing and layout; xi-web
  supplies theme tokens and feature data/actions. No arbitrary className/style
  props on public controls or redundant styling wrappers. Use semantic layout
  props for dynamic dimensions; export only useful consumer-facing concepts.
- Separate generic `src/ui` from agent-specific `src/agent`; generic UI must not
  depend on agent views, and the library must not own xi-specific state.

## Safety

- Keep model shell commands in Microsandbox; a working directory is not isolation.
  Never expose VM lifecycle, host-transfer operations, or GitHub credentials to
  the model. Apply the resolved HTTPS allowlist; standalone VMs default to offline.
- Host GitHub writes require an explicit publication grant, the session repository
  and branch, and server Git authentication. Never mount or edit the host checkout;
  seed guest repositories with Git bundles and use the authenticated proxy for remote operations.

## Testing and delivery

- Prefer unit tests; use integration or E2E only for behavior requiring real
  boundaries. Avoid duplicate coverage across scopes. Test coding-agent-ui
  independently with Node/jsdom; use browsers for layout, browser APIs and
  cross-feature behavior. Keep shared fixtures at the test root.
- Keep test data and assertions understandable locally. Name values whose meaning
  depends on external context; keep self-explanatory literals inline.
- Run applicable checks in CONTRIBUTING.md. Live coding E2E requires a real VM
  and provider; mocks do not qualify.
- Keep concept-modeling skills minimal and task-specific; do not leak answers,
  overfit the benchmark, or migrate its Sefia-based implementation.
- Keep comments and docs concise; write repository content, commits and PRs in
  English. Use Unicode escapes in examples when needed to preserve behavior.
