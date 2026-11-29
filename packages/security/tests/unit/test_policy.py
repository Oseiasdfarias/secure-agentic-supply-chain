from pathlib import Path

import pytest

from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.auth.model import READ, WRITE, Credentials, Principal
from supplychain.security.auth.policy import authorize


def test_authorize_allows_and_forbids():
    analyst = Principal("analyst-client", frozenset({READ}))
    authorize(analyst, READ)
    with pytest.raises(ForbiddenError, match="forbidden: requires supplychain/write"):
        authorize(analyst, WRITE)
    assert analyst.has(READ)
    assert not analyst.has(WRITE)


def test_credentials_hide_the_token():
    creds = Credentials("eyJhbGciOiJSUzI1NiJ9.secret.sig")
    assert "secret" not in repr(creds)
    assert "secret" not in str(creds)
    assert creds.as_header() == {"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.secret.sig"}


@pytest.mark.parametrize("pattern", [r"(a+)+$", r"(\w*)*x", r"(?:\d+)*", r"((ab)*)+"])
def test_guardrail_regex_with_nested_quantifiers_is_rejected(tmp_path, pattern):
    import yaml

    from supplychain.security.guardrails.yaml_policy import load_guardrail_policy

    root = Path(__file__).resolve().parents[4]
    doc = yaml.safe_load((root / "policy/guardrail.yaml").read_text())
    doc["sensitiveInformationPolicyConfig"]["regexesConfig"][0]["pattern"] = pattern
    path = tmp_path / "g.yaml"
    path.write_text(yaml.safe_dump(doc))
    with pytest.raises(ValueError, match="nested quantifier"):
        load_guardrail_policy(path)
