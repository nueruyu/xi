"""HTTP compatibility for clients that edit the repository rules and hosts separately."""

import json
import tomllib
from typing import cast

from pydantic import BaseModel, Field, computed_field
from xi_core.application.environment import EnvironmentDTO, SaveEnvironmentRequest
from xi_core.domain.environment_policy import (
    WebResearchPolicy,
    append_explicit_https_hosts,
    explicit_https_hosts_section,
)


def _repository_policy_text(text: str) -> str:
    root = tomllib.loads(text)
    network = root.get("network")
    research = root.get("web_research")
    if network is None and research is None:
        return text
    # Retain repository comments when the network section was appended verbatim.
    prefix = text
    if research is not None:
        prefix = _without_section(prefix, WebResearchPolicy.parse(research).to_toml())
    if network is not None:
        hosts = network.get("allowed_https_hosts", {})
        prefix = _without_section(
            prefix, explicit_https_hosts_section(hosts.get("add", []))
        )
    if set(tomllib.loads(prefix)) <= {"repositories"}:
        return prefix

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


def _without_section(text: str, section: str) -> str:
    return "" if text == section else text.removesuffix("\n" + section)


class EnvironmentWrite(SaveEnvironmentRequest):
    repository_policy: str | None = None
    https_hosts: list[str] | None = Field(default=None, max_length=64)

    def policy_for(self, previous: str) -> str:
        if self.https_hosts is None and self.repository_policy is None:
            return super().policy_for(previous)
        policy = self.environment_policy
        if policy is None:
            policy = self.repository_policy
        if policy is None:
            policy = _repository_policy_text(previous)
        if self.https_hosts is not None:
            policy = append_explicit_https_hosts(policy, self.https_hosts)
        if self.environment_policy is None:
            research = tomllib.loads(previous).get("web_research")
            if research is not None and "web_research" not in tomllib.loads(policy):
                return policy + "\n" + WebResearchPolicy.parse(research).to_toml()
        return policy


class EnvironmentPayload(EnvironmentDTO):
    @computed_field
    @property
    def repository_policy(self) -> str:
        return _repository_policy_text(self.environment_policy)


class EnvironmentResult(BaseModel):
    environment: EnvironmentPayload


class EnvironmentList(BaseModel):
    environments: list[EnvironmentPayload]
