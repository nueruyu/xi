import json
import re
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import cast

from toml_policy import Policy

from .repository_access import repository_schema

_defaults = json.loads(
    files("xi_core.domain")
    .joinpath("environment-defaults.json")
    .read_text(encoding="utf-8")
)
DEFAULT_HTTPS_HOSTS: tuple[str, ...] = tuple(_defaults["httpsHosts"])
DEFAULT_IMAGE: str = _defaults["image"]
_label = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _hosts(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError("Expected an array of exact HTTPS hostnames.")
    entries: list[str] = []
    for item in cast(list[object], value):
        if not isinstance(item, str):
            raise ValueError("Expected an array of exact HTTPS hostnames.")
        entries.append(item.strip().lower())
    hosts = tuple(dict.fromkeys(entries))
    for host in hosts:
        labels = host.split(".")
        if (
            len(host) > 253
            or len(labels) < 2
            or labels[-1].isdigit()
            or not all(_label.fullmatch(part) for part in labels)
        ):
            raise ValueError("Enter exact HTTPS hostnames without URLs or wildcards.")
    if len(hosts) > 64:
        raise ValueError("At most 64 HTTPS hosts are supported.")
    return hosts


def _table(value: object, keys: set[str], path: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a TOML table.")
    table = cast(dict[str, object], value)
    for key in table:
        if key not in keys:
            raise ValueError(f"{path}.{key}: unknown policy key.")
    return table


@dataclass(frozen=True)
class EnvironmentPolicy:
    repositories: Policy
    inherit: bool
    add: tuple[str, ...]
    remove: tuple[str, ...]

    @classmethod
    def parse(cls, text: str, repositories: Collection[str]) -> "EnvironmentPolicy":
        root = _table(tomllib.loads(text), {"repositories", "network"}, "policy")
        network = _table(root.get("network", {}), {"allowed_https_hosts"}, "network")
        hosts = _table(
            network.get("allowed_https_hosts", {}),
            {"inherit", "add", "remove"},
            "network.allowed_https_hosts",
        )
        inherit = hosts.get("inherit", True)
        if not isinstance(inherit, bool):
            raise ValueError("network.allowed_https_hosts.inherit: expected a boolean.")
        add, remove = _hosts(hosts.get("add", [])), _hosts(hosts.get("remove", []))
        if set(add).intersection(remove):
            raise ValueError("A host cannot appear in both add and remove.")
        return cls(
            repository_schema.from_document(root, scopes=repositories),
            inherit,
            add,
            remove,
        )

    def allowed_hosts(self, parent: tuple[str, ...]) -> tuple[str, ...]:
        inherited = parent if self.inherit else ()
        hosts = tuple(
            dict.fromkeys(
                host for host in (*inherited, *self.add) if host not in self.remove
            )
        )
        if len(hosts) > 64:
            raise ValueError("At most 64 effective HTTPS hosts are supported.")
        return hosts


def repository_policy_text(text: str) -> str:
    """Project a combined policy for clients that still write a separate host list."""
    root = tomllib.loads(text)
    if "network" not in root:
        return text
    # A legacy round trip can retain all original repository comments and formatting.
    prefix, separator, tail = text.rpartition(
        "[network.allowed_https_hosts]\ninherit = false\nadd = "
    )
    if separator and len(tail.splitlines()) == 1:
        return prefix.removesuffix("\n")
    sections: list[str] = []
    for slug, rules in root.get("repositories", {}).items():
        sections.append(f"[repositories.{json.dumps(slug)}]")
        for key, value in rules.items():
            if isinstance(value, dict):
                sections.extend(
                    f"{key}.{scope} = {json.dumps(decision)}"
                    for scope, decision in cast(dict[str, str], value).items()
                )
            else:
                sections.append(f"{key} = {json.dumps(value)}")
    return "\n".join(sections)


def legacy_environment_policy(text: str, hosts: list[str]) -> str:
    if "network" in tomllib.loads(text):
        raise ValueError(
            "Set HTTPS hosts in either the TOML policy or the legacy host list."
        )
    return (
        text
        + ("\n" if text else "")
        + "[network.allowed_https_hosts]\ninherit = false\nadd = "
        + json.dumps(_hosts(hosts))
        + "\n"
    )
