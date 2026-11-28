import tomllib

import pytest
from toml_policy import PolicySchema, resolve


def test_layers_resolve_per_operation_without_replacing_the_scope() -> None:
    schema = PolicySchema("jobs", ("run.manual", "run.scheduled", "cancel"))
    base = schema.parse(
        '[jobs."build/a"]\nrun.manual = "allow"\nrun.scheduled = "allow"\ncancel = "deny"'
    )
    overlay = schema.parse('[jobs."build/a"]\nrun.manual = "ask"')
    assert resolve((overlay, base), "build/a", "run.manual") == "ask"
    assert resolve((overlay, base), "build/a", "run.scheduled") == "allow"
    assert resolve((overlay, base), "build/a", "cancel") == "deny"
    assert resolve((overlay, base), "build/b", "cancel") is None


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('[jobs.build\nrun.manual = "allow"', "Invalid policy TOML"),
        ('[repos.build]\nrun.manual = "allow"', "unknown policy key"),
        ('jobs = "deny"', "expected a TOML table"),
        ('[jobs.test]\nrun.manual = "allow"', "scope is not registered"),
        ('[jobs.build]\nrun = "allow"', "expected a TOML table"),
        ('[jobs.build]\nrun.mannual = "allow"', "unknown operation"),
        ('[jobs.build]\n"run.manual" = "allow"', "unknown operation"),
        ("[jobs.build]\nrun.manual = true", "expected allow, ask or deny"),
        ('[jobs.build]\nrun.manual = "inherit"', "expected allow, ask or deny"),
    ],
)
def test_parse_rejects_invalid_rules(text: str, message: str) -> None:
    schema = PolicySchema("jobs", ("run.manual", "run.scheduled"))
    with pytest.raises(ValueError, match=message):
        schema.parse(text, scopes=("build",))


def test_schema_distinguishes_an_operation_from_a_table() -> None:
    with pytest.raises(ValueError, match="cannot also be a table"):
        PolicySchema("jobs", ("run", "run.manual"))


def test_policy_section_can_share_a_document_with_other_configuration() -> None:
    document = tomllib.loads(
        '''[network."pypi.org"]
https = "allow"
[startup]
working_directory = "/project"'''
    )
    schema = PolicySchema("network", ("https",))
    policy = schema.from_document(document)
    assert policy.decision("pypi.org", "https") == "allow"
    assert policy.decision("example.org", "https") is None
