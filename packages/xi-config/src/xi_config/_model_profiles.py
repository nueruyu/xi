import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal, TypeAlias, cast, get_args

DEFAULT_CODING_MODEL = "openai:gpt-5.4"
ReasoningEffort: TypeAlias = Literal[
    "none", "minimal", "low", "medium", "high", "xhigh", "max"
]
_PROFILE_KEYS = frozenset(
    {"model", "reasoning_effort", "temperature", "max_tokens", "context_window"}
)


class ModelProfile(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class ModelProfileSettings:
    model: str
    reasoning_effort: ReasoningEffort | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    context_window: int | None = None


@dataclass(frozen=True, slots=True)
class ModelProfiles:
    low: ModelProfileSettings
    medium: ModelProfileSettings
    high: ModelProfileSettings

    def resolve(self, profile: ModelProfile) -> ModelProfileSettings:
        return {
            ModelProfile.LOW: self.low,
            ModelProfile.MEDIUM: self.medium,
            ModelProfile.HIGH: self.high,
        }[profile]

    @classmethod
    def from_legacy(
        cls, model: str = DEFAULT_CODING_MODEL, reasoning_effort: str | None = None
    ) -> "ModelProfiles":
        settings = _parse_profile(
            {"model": model, "reasoning_effort": reasoning_effort}, "legacy model"
        )
        return cls(settings, settings, settings)

    @classmethod
    def load(cls, path: Path) -> "ModelProfiles":
        try:
            return cls.parse(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"{path}: {exc}") from exc

    @classmethod
    def parse(cls, text: str) -> "ModelProfiles":
        try:
            document = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Invalid configuration TOML: {exc}") from exc
        _reject_unknown_keys(document, {"models"}, "configuration")
        models = _table(document.get("models"), "models")
        _reject_unknown_keys(
            models, {profile.value for profile in ModelProfile}, "models"
        )
        profiles = {
            profile: _parse_profile(
                _table(models.get(profile.value), f"models.{profile.value}"),
                f"models.{profile.value}",
            )
            for profile in ModelProfile
        }
        return cls(
            profiles[ModelProfile.LOW],
            profiles[ModelProfile.MEDIUM],
            profiles[ModelProfile.HIGH],
        )


def _table(value: object, location: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{location}: expected a TOML table.")
    return cast(dict[str, object], value)


def _reject_unknown_keys(
    table: Mapping[str, object], allowed: set[str], location: str
) -> None:
    for key in table:
        if key not in allowed:
            raise ValueError(f"{location}.{key}: unknown configuration key.")


def _parse_profile(table: Mapping[str, object], location: str) -> ModelProfileSettings:
    for key in table:
        if key not in _PROFILE_KEYS:
            raise ValueError(f"{location}.{key}: unknown configuration key.")
    model = table.get("model")
    if (
        not isinstance(model, str)
        or not model
        or any(character.isspace() for character in model)
        or model.startswith(":")
        or model.endswith(":")
    ):
        raise ValueError(f"{location}.model: expected a model identifier.")
    effort = table.get("reasoning_effort")
    if effort is not None and (
        not isinstance(effort, str) or effort not in get_args(ReasoningEffort)
    ):
        choices = ", ".join(get_args(ReasoningEffort))
        raise ValueError(f"{location}.reasoning_effort: expected one of {choices}.")
    temperature = table.get("temperature")
    if temperature is not None and (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not 0 <= temperature <= 2
    ):
        raise ValueError(f"{location}.temperature: expected a number from 0 to 2.")
    max_tokens = table.get("max_tokens")
    if max_tokens is not None and (
        isinstance(max_tokens, bool)
        or not isinstance(max_tokens, int)
        or max_tokens <= 0
    ):
        raise ValueError(f"{location}.max_tokens: expected a positive integer.")
    context_window = table.get("context_window")
    if context_window is not None and (
        isinstance(context_window, bool)
        or not isinstance(context_window, int)
        or context_window <= 0
    ):
        raise ValueError(f"{location}.context_window: expected a positive integer.")
    return ModelProfileSettings(
        model,
        cast(ReasoningEffort | None, effort),
        float(temperature) if temperature is not None else None,
        max_tokens,
        context_window,
    )
