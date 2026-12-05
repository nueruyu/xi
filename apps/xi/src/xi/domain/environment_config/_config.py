import json
import re
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import Literal, cast

from xi_config import Policy

from ..repository_access import repository_schema

_defaults = json.loads(
    files("xi.domain").joinpath("environment-defaults.json").read_text(encoding="utf-8")
)
DEFAULT_HTTPS_HOSTS: tuple[str, ...] = tuple(_defaults["httpsHosts"])
DEFAULT_IMAGE: str = _defaults["image"]
_label = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _parse_https_hosts(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError("Expected an array of exact HTTPS hostnames.")
    entries: list[str] = []
    for item in cast(list[object], value):
        if not isinstance(item, str):
            raise ValueError("Expected an array of exact HTTPS hostnames.")
        entries.append(item)
    return _normalize_https_hosts(entries)


def _normalize_https_hosts(hosts: list[str]) -> tuple[str, ...]:
    normalized = tuple(dict.fromkeys(host.strip().lower() for host in hosts))
    for host in normalized:
        labels = host.split(".")
        if (
            len(host) > 253
            or len(labels) < 2
            or labels[-1].isdigit()
            or not all(_label.fullmatch(part) for part in labels)
        ):
            raise ValueError("Enter exact HTTPS hostnames without URLs or wildcards.")
    if len(normalized) > 64:
        raise ValueError("At most 64 HTTPS hosts are supported.")
    return normalized


def explicit_https_hosts_section(hosts: list[str]) -> str:
    return (
        "[network.allowed_https_hosts]\n"
        "inherit = false\n"
        f"add = {json.dumps(_normalize_https_hosts(hosts))}\n"
    )


def append_explicit_https_hosts(text: str, hosts: list[str]) -> str:
    if "network" in tomllib.loads(text):
        raise ValueError("The policy already defines a network section.")
    section = explicit_https_hosts_section(hosts)
    return f"{text}\n{section}" if text else section


def _table(value: object, keys: set[str], path: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a TOML table.")
    table = cast(dict[str, object], value)
    for key in table:
        if key not in keys:
            raise ValueError(f"{path}.{key}: unknown policy key.")
    return table


WebResearchMode = Literal["public", "allowlist", "disabled"]


@dataclass(frozen=True, slots=True)
class WebResearchPolicy:
    mode: WebResearchMode
    allowed_hosts: tuple[str, ...] = ()

    def to_toml(self) -> str:
        section = f'[web_research]\nmode = "{self.mode}"\n'
        if self.mode == "allowlist":
            section += f"allowed_hosts = {json.dumps(self.allowed_hosts)}\n"
        return section

    @classmethod
    def parse(cls, value: object) -> "WebResearchPolicy":
        section = _table(value, {"mode", "allowed_hosts"}, "web_research")
        mode = section.get("mode")
        if mode == "allowlist":
            hosts = _parse_https_hosts(section.get("allowed_hosts"))
            if not hosts:
                raise ValueError("web_research.allowed_hosts must contain a hostname.")
            return cls("allowlist", hosts)
        if mode not in ("public", "disabled"):
            raise ValueError(
                "web_research.mode must be public, allowlist, or disabled."
            )
        if "allowed_hosts" in section:
            raise ValueError("web_research.allowed_hosts requires allowlist mode.")
        return cls("public" if mode == "public" else "disabled")


@dataclass(frozen=True, slots=True)
class NetworkPolicy:
    inherit: bool
    add: tuple[str, ...]
    remove: tuple[str, ...]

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


@dataclass(frozen=True, slots=True)
class EnvironmentConfig:
    repositories: Policy
    network: NetworkPolicy
    web_research: WebResearchPolicy | None

    @classmethod
    def parse(cls, text: str, repositories: Collection[str]) -> "EnvironmentConfig":
        root = _table(
            tomllib.loads(text), {"repositories", "network", "web_research"}, "policy"
        )
        network = _table(root.get("network", {}), {"allowed_https_hosts"}, "network")
        hosts = _table(
            network.get("allowed_https_hosts", {}),
            {"inherit", "add", "remove"},
            "network.allowed_https_hosts",
        )
        inherit = hosts.get("inherit", True)
        if not isinstance(inherit, bool):
            raise ValueError("network.allowed_https_hosts.inherit: expected a boolean.")
        add, remove = (
            _parse_https_hosts(hosts.get("add", [])),
            _parse_https_hosts(hosts.get("remove", [])),
        )
        if set(add).intersection(remove):
            raise ValueError("A host cannot appear in both add and remove.")
        return cls(
            repository_schema.from_document(root, scopes=repositories),
            NetworkPolicy(inherit, add, remove),
            WebResearchPolicy.parse(root["web_research"])
            if "web_research" in root
            else None,
        )
