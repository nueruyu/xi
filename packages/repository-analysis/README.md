# repository-analysis

Analyze repositories without a framework-specific task runner. The Python
library has no mandatory third-party dependencies. It discovers uv and npm
workspace members, resolves declared local project dependencies, and computes
reverse-transitive change impact. It does not execute application tests.

```python
from pathlib import Path, PurePosixPath
from repository_analysis import discover_projects, analyze_impact

graph = discover_projects(Path.cwd())
result = analyze_impact(graph, [PurePosixPath("packages/example/src/model.py")])
```

Use `repository-analysis graph`, `affected --base <ref> --head <ref>`, and
`check --language python` with optional `--root` and `--policy` arguments.
`affected --all` forces a full result; JSON reports explain affected projects.
The source launcher `python3 packages/repository-analysis/run.py` works without
installing the Python package.

The optional Python `architecture` extra provides Ruff, Grimp and Import Linter.
Install the package's npm development dependencies for TypeScript architecture
checks, which use ESLint. Python checks run in an environment with the target
Python projects importable. Architecture configuration is separate from the
project catalog within the same policy file.

## Architecture

`project`, `impact`, and `architecture` own language-independent models,
graph traversal, impact selection, and rule orchestration. Concrete workspace
and manifest discovery, language-specific settings, endpoint interpretation,
and checker execution live in `adapters/python` and `adapters/javascript`.
Register an implementation in `_composition.py`; do not add language branches
to the analysis core. Discovery and architecture adapters are separate
capabilities so an ecosystem can support either independently.

Project configuration stores language-specific settings under
`[projects.<id>.options]` (for example `module` or `tsconfig`). Checker-specific
settings are under `[architecture.projects.<id>.options]`. A project graph
also records the definition filenames recognized by its discovery adapters.
Additional paths that require full verification can be declared via
`impact.full_on`.

Project discovery supports explicit project roots, PEP 621 and npm manifests,
and uv/npm workspace patterns. Other build systems, dynamic dependencies,
unresolved workspace references and unknown inputs must not be assumed safe:
unclassified changes and detected incomplete graphs select the full workspace.
Manifest edits select the full workspace to account for removed edges or projects.
Declare non-manifest relationships and special inputs explicitly; this is
project-level impact analysis, not file-level import inference.

See the repository's policy for an example of cross-language generated
inputs, lockfile rules and architecture constraints.

### Dependency selectors

A forbidden dependency rule selects project-relative files or directories via
`path`, or selects a configured `layer` or project. Path selectors support glob
patterns (`*`, `**`, `?`, and character classes); a trailing `/` in a glob
selects only directories. Globs expand against the checkout before language
adapters interpret the concrete paths. A directory denotes its entire subtree.
Unmatched globs select nothing; exact paths retain their existing meaning.

For example, prohibit direct imports between separate folders:

```toml
[[architecture.projects.example.dependencies.forbidden]]
name = "Independent application modules"
from = [{ path = "src/application/*/" }]
to = [{ path = "src/application/*/" }]
scope = "direct"
exclude_same = true
except = [
    { from = "src/application/run", to = "src/application/jobs" },
    { from = "src/application/*/", to = "src/application/shared" },
]
```

`exclude_same` excludes pairs whose matched endpoints are identical, not pairs
of files within arbitrary overlapping patterns. Each exception excludes pairs
of endpoints selected by the enclosing rule. Exception endpoints accept the
same selectors, with a project-relative string as shorthand for a path selector
in a project-local rule. Exceptions remove endpoint pairs from that rule only. Excluding A to B does not
exempt A to C through B under a transitive rule.

### External module allowlists

Define external dependencies in the same policy as internal dependency rules:

```toml
[[architecture.projects.example.dependencies.allowed]]
name = "Domain external dependencies"
from = [{ layer = "domain" }]
to = []
target = "external"
scope = "direct"

[[architecture.projects.example.dependencies.allowed]]
name = "Application external dependencies"
from = [{ layer = "application" }]
to = [{ module = "pydantic.**" }]
target = "external"
scope = "direct"
```

The source selectors have the same meaning as forbidden dependency selectors.
The target selects module names rather than file paths. No rule means no
external restriction; an empty target list permits only standard-library
and own-project imports. Every applicable rule must permit an import.
Internal dependency rules still apply independently.

Python patterns use dotted import names (not distribution names). TypeScript
patterns use module specifiers separated by slashes, e.g. `@scope/package/**`.
An exact name matches itself, `*` matches one segment, and `**` matches zero
or more segments. For example, `xi_config.*.aaa` matches `xi_config.rules.aaa`
but not `xi_config.rules.extra.aaa`. Python's `from package import name`
checks both the module and qualified name, without importing packages to
distinguish submodules from symbols.

The Python adapter automatically permits modules recognized by the running
interpreter as standard-library or built-in. The TypeScript adapter permits
Node built-ins and resolves local aliases using the project's TypeScript
resolver. Other workspace packages are external to the importing project.
The rules check statically named direct imports, including type imports;
computed dynamic imports are not analyzed. Adapters without external-module
support reject these rules rather than ignoring them.
