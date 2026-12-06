from pathlib import Path

import pytest
from xi_config import ModelProfile, ModelProfiles, ModelProfileSettings

_CONFIG = """
[models.low]
model = "openai:small"
reasoning_effort = "none"

[models.medium]
model = "openai:standard"
temperature = 0.5
max_tokens = 1024
context_window = 64000

[models.high]
model = "openrouter:provider/large"
reasoning_effort = "xhigh"
"""


def test_profiles_are_resolved_independently() -> None:
    profiles = ModelProfiles.parse(_CONFIG)
    assert profiles.resolve(ModelProfile.LOW) == ModelProfileSettings(
        "openai:small", "none"
    )
    assert profiles.resolve(ModelProfile.MEDIUM) == ModelProfileSettings(
        "openai:standard", temperature=0.5, max_tokens=1024, context_window=64000
    )
    assert profiles.resolve(ModelProfile.HIGH) == ModelProfileSettings(
        "openrouter:provider/large", "xhigh"
    )


def test_legacy_model_applies_to_every_profile() -> None:
    profiles = ModelProfiles.from_legacy("openai:standard", "high")
    assert all(
        profiles.resolve(profile) == ModelProfileSettings("openai:standard", "high")
        for profile in ModelProfile
    )


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[models.low", "Invalid configuration TOML"),
        (_CONFIG.replace("[models.high]", "[models.extra]"), "models.extra"),
        (_CONFIG.split("[models.high]")[0], "models.high"),
        (_CONFIG.replace('model = "openai:small"', 'model = ""'), "models.low.model"),
        (_CONFIG.replace('model = "openai:small"', "model = true"), "models.low.model"),
        (
            _CONFIG.replace(
                'reasoning_effort = "xhigh"', 'reasoning_effort = "higher"'
            ),
            "models.high.reasoning_effort",
        ),
        (_CONFIG.replace("temperature = 0.5", "temperature = true"), "temperature"),
        (_CONFIG.replace("temperature = 0.5", "temperature = 3"), "temperature"),
        (_CONFIG.replace("max_tokens = 1024", "max_tokens = 0"), "max_tokens"),
        (
            _CONFIG.replace("context_window = 64000", "context_window = 0"),
            "context_window",
        ),
        (_CONFIG.replace("max_tokens = 1024", "max_tokens = 1.5"), "max_tokens"),
        (_CONFIG.replace("max_tokens = 1024", "max_token = 1024"), "max_token"),
        (_CONFIG + "\n[unknown]\n", "configuration.unknown"),
    ],
)
def test_invalid_configurations_are_rejected(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ModelProfiles.parse(text)


def test_load_reports_the_file_path(tmp_path: Path) -> None:
    path = tmp_path / "xi.toml"
    path.write_text(_CONFIG, encoding="utf-8")
    assert ModelProfiles.load(path) == ModelProfiles.parse(_CONFIG)
    path.write_text("[models.low", encoding="utf-8")
    with pytest.raises(ValueError, match="xi.toml"):
        ModelProfiles.load(path)
