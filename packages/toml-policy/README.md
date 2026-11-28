# toml-policy

A dependency-free Python library for named sets of operation rules. It
validates TOML against a caller-supplied schema and combines policy layers
in priority order. It does not identify users or enforce permissions.

```python
from toml_policy import PolicySchema, resolve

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
