# xi-config

A dependency-free Python library for xi configuration. It defines model profiles
and validates TOML. Its independent operation-policy mechanism combines policy
layers in priority order; it does not identify users or enforce permissions.

## Model profiles

`ModelProfiles.load(path)` reads the server configuration; `resolve(ModelProfile.MEDIUM)`
returns the configured model identifier and inference settings. All three profiles
are required in a configuration file. Provider-specific interpretation and task
routing belong to the application, not this package. See `xi.example.toml` in the
repository root for an example.

`reasoning_effort` describes a requested level, not a guaranteed capability.
Validation here checks the configuration vocabulary, not whether a particular
provider or model supports that level. The inference adapter delegates the
provider-specific interpretation to its SDK; the effective level may differ.
In particular, `none` requests disabled reasoning but does not guarantee it.

## Scoped operation policies

```python
from xi_config import PolicySchema, resolve

schema = PolicySchema("jobs", operations=("run.manual", "run.scheduled"))
defaults = schema.parse('[jobs.release]\nrun.scheduled = "allow"', scopes=("release",))
override = schema.parse('[jobs.release]\nrun.manual = "ask"', scopes=("release",))
assert resolve((override, defaults), "release", "run.manual") == "ask"
assert resolve((override, defaults), "release", "run.scheduled") == "allow"
```

A rule can be `allow`, `ask`, or `deny`. Scope names may be quoted TOML keys.
Dotted operation names describe nested TOML keys. An optional scope whitelist
lets an application reject misspelled or unregistered names. A missing rule
resolves to `None`, leaving defaults and the meaning of `ask` to the caller.

When a policy is part of a larger TOML configuration, decode the document in
the host and call `schema.from_document(document)`. For example, an application
could define an `https` decision per host next to separate startup settings.

```toml
[network."pypi.org"]
https = "allow"

[startup]
commands = [["python", "--version"]]
```

`PolicySchema("network", ("https",)).from_document(document)` reads only
`network`. The host must define the default network decision and validate and
apply any startup settings itself. This is a configuration example, not a
format accepted by xi today.
