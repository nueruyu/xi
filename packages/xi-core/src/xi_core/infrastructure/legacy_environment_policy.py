"""Translate the previous separate repository-policy and HTTPS-host fields."""

import json
import tomllib
from typing import cast

from ..domain.environment_policy import normalize_https_hosts

_EXPLICIT_HOST_LIST = "[network.allowed_https_hosts]\ninherit = false\nadd = "


def repository_policy_text(text: str) -> str:
    """Project a combined policy for clients that still write a separate host list."""
    root = tomllib.loads(text)
    if "network" not in root:
        return text
    # A legacy round trip can retain all original repository comments and formatting.
    prefix, separator, tail = text.rpartition(_EXPLICIT_HOST_LIST)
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
        + _EXPLICIT_HOST_LIST
        + json.dumps(normalize_https_hosts(hosts))
        + "\n"
    )
