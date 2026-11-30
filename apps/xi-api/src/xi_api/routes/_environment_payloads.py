"""HTTP compatibility for clients that edit the repository rules and hosts separately."""

import json
import tomllib
from typing import cast

from pydantic import AliasChoices, BaseModel, Field, computed_field
from xi_core.application.environment import EnvironmentDTO, SaveEnvironmentRequest
from xi_core.domain.environment_policy import (
    append_explicit_https_hosts,
    explicit_https_hosts_section,
)


def _repository_policy_text(text: str) -> str:
    root = tomllib.loads(text)
    network = root.get("network")
    if network is None:
        return text
    hosts = network.get("allowed_https_hosts", {})
    # Retain repository comments when the network section was appended verbatim.
    section = explicit_https_hosts_section(hosts.get("add", []))
    if text == section:
        return ""
    if text.endswith("\n" + section):
        return text.removesuffix("\n" + section)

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


class EnvironmentWrite(SaveEnvironmentRequest):
    environment_policy: str | None = Field(
        default=None,
        validation_alias=AliasChoices("environment_policy", "repository_policy"),
    )
    https_hosts: list[str] | None = Field(default=None, max_length=64)

    def policy_for(self, previous: str) -> str:
        if self.https_hosts is None:
            return super().policy_for(previous)
        repositories = (
            self.environment_policy
            if self.environment_policy is not None
            else _repository_policy_text(previous)
        )
        return append_explicit_https_hosts(repositories, self.https_hosts)


class EnvironmentPayload(EnvironmentDTO):
    @computed_field
    @property
    def repository_policy(self) -> str:
        return _repository_policy_text(self.environment_policy)


class EnvironmentResult(BaseModel):
    environment: EnvironmentPayload


class EnvironmentList(BaseModel):
    environments: list[EnvironmentPayload]
