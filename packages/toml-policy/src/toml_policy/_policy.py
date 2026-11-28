import tomllib
from collections.abc import Collection, Iterable, Mapping
from typing import Literal, cast

Decision = Literal["allow", "ask", "deny"]


class Policy:
    """One layer of validated rules, indexed by scope and operation."""

    def __init__(self, rules: Mapping[str, Mapping[str, Decision]]) -> None:
        self._rules = {scope: dict(operations) for scope, operations in rules.items()}

    def decision(self, scope: str, operation: str) -> Decision | None:
        rules = self._rules.get(scope)
        return rules.get(operation) if rules is not None else None


class PolicySchema:
    """Name the scope table and allowed operation keys before reading a policy."""

    def __init__(self, section: str, operations: Collection[str]) -> None:
        paths = frozenset(tuple(operation.split(".")) for operation in operations)
        prefixes = frozenset(
            path[:length] for path in paths for length in range(1, len(path))
        )
        if not section or not paths or any(not all(path) for path in paths):
            raise ValueError("A scope table and nonempty operation paths are required.")
        if paths & prefixes:
            raise ValueError("An operation cannot also be a table.")
        self._section = section
        self._paths = paths
        self._prefixes = prefixes

    def parse(self, text: str, *, scopes: Collection[str] | None = None) -> Policy:
        try:
            root = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Invalid policy TOML: {exc}") from exc
        for key in root:
            if key != self._section:
                raise ValueError(f"{key}: unknown policy key.")
        return self.from_document(root, scopes=scopes)

    def from_document(
        self, document: Mapping[str, object], *, scopes: Collection[str] | None = None
    ) -> Policy:
        """Read this policy section from a config whose top-level keys the caller owns."""
        table = _table(document.get(self._section, {}), self._section)
        allowed = None if scopes is None else frozenset(scopes)
        rules: dict[str, dict[str, Decision]] = {}
        for scope, value in table.items():
            label = f"{self._section}.{scope}"
            if allowed is not None and scope not in allowed:
                raise ValueError(f"{label}: scope is not registered.")
            rule: dict[str, Decision] = {}
            self._read_operations(_table(value, label), label, (), rule)
            rules[scope] = rule
        return Policy(rules)

    def _read_operations(
        self,
        table: Mapping[str, object],
        label: str,
        parent: tuple[str, ...],
        into: dict[str, Decision],
    ) -> None:
        for key, value in table.items():
            path = (*parent, key)
            operation = ".".join(path)
            location = f"{label}.{operation}"
            if path in self._prefixes:
                self._read_operations(_table(value, location), label, path, into)
            elif path not in self._paths:
                raise ValueError(f"{location}: unknown operation.")
            elif isinstance(value, str) and value in ("allow", "ask", "deny"):
                into[operation] = value
            else:
                raise ValueError(f"{location}: expected allow, ask or deny.")


def _table(value: object, location: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{location}: expected a TOML table.")
    # tomllib returns string keys for both named and inline tables.
    return cast(dict[str, object], value)


def resolve(policies: Iterable[Policy], scope: str, operation: str) -> Decision | None:
    """Return the first configured rule, or None so the caller can apply a default."""
    for policy in policies:
        rule = policy.decision(scope, operation)
        if rule is not None:
            return rule
    return None
