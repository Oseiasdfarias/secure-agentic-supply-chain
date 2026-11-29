import re
from pathlib import Path
from typing import ClassVar

import pytest

from supplychain.security.pii.errors import PiiBlockedError
from supplychain.security.pii.model import Finding, PiiType
from supplychain.security.pii.policy import Action, DataPolicy
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.vaults import InMemoryVault
from supplychain.security.pii.yaml_policy import load_policy

ROOT = Path(__file__).resolve().parents[4]
CPF = "529.982.247-25"


class RegexDetector:
    """Fake detector: CPFs, a few names, phones — enough to exercise the service."""

    PATTERNS: ClassVar[list[tuple[PiiType, str, float]]] = [
        (PiiType.CPF, r"\d{3}\.\d{3}\.\d{3}-\d{2}", 0.9),
        (PiiType.PERSON, r"Júlia Vieira|Ana Souza|Júlia", 0.85),
        (PiiType.PHONE, r"\(\d{2}\) \d{4,5}-\d{4}", 0.8),
    ]

    def detect(self, text: str) -> list[Finding]:
        return [
            Finding(kind, m.start(), m.end(), score)
            for kind, pattern, score in self.PATTERNS
            for m in re.finditer(pattern, text)
        ]


def make(policy: DataPolicy | None = None) -> Pseudonymizer:
    return Pseudonymizer(RegexDetector(), InMemoryVault(), policy or DataPolicy({}))


def test_replaces_every_finding_with_actor_scoped_tokens():
    p = make()
    r = p.pseudonymize(f"Júlia Vieira, CPF {CPF}, tel (51) 99876-5432; Ana Souza também", "analyst-client")
    assert r.text == "<PERSON_1>, CPF <CPF_1>, tel <PHONE_1>; <PERSON_2> também"
    assert r.counts == {PiiType.PERSON: 2, PiiType.CPF: 1, PiiType.PHONE: 1}


def test_overlaps_keep_the_longest_span():
    assert make().pseudonymize("Júlia Vieira", "a").text == "<PERSON_1>"


def test_same_value_same_token_and_round_trip():
    p = make()
    first = p.pseudonymize(f"CPF {CPF}", "a").text
    second = p.pseudonymize(f"de novo {CPF}", "a").text
    assert first == "CPF <CPF_1>"
    assert second == "de novo <CPF_1>"
    assert p.resolve_text("pedidos de <CPF_1>", "a") == f"pedidos de {CPF}"


def test_unknown_and_foreign_tokens_stay_as_they_are():
    p = make()
    p.pseudonymize(f"CPF {CPF}", "analyst-client")
    assert p.resolve_text("<CPF_99> e <CPF_1 >", "analyst-client") == "<CPF_99> e <CPF_1 >"
    assert p.resolve_text("<CPF_1>", "supervisor-client") == "<CPF_1>"


def test_resolve_value_walks_tool_arguments():
    p = make()
    p.pseudonymize(f"CPF {CPF}", "a")
    args = {"cpf": "<CPF_1>", "limit": 5, "filters": ["<CPF_1>", {"x": "<CPF_1>"}]}
    assert p.resolve_value(args, "a") == {"cpf": CPF, "limit": 5, "filters": [CPF, {"x": CPF}]}


def test_mask_block_and_allow_actions():
    masked = make(DataPolicy({PiiType.PHONE: Action.MASK})).pseudonymize("tel (51) 99876-5432", "a")
    assert masked.text == "tel <PHONE>"
    allowed = make(DataPolicy({PiiType.PERSON: Action.ALLOW})).pseudonymize("Ana Souza", "a")
    assert allowed.text == "Ana Souza"
    with pytest.raises(PiiBlockedError) as exc:
        make(DataPolicy({PiiType.CPF: Action.BLOCK})).pseudonymize(f"CPF {CPF}", "a")
    assert CPF not in str(exc.value)
    assert "CPF" in str(exc.value)


def test_policy_file_loads_and_rejects_unknown_types(tmp_path):
    policy = load_policy(ROOT / "policy" / "data-classification.yaml")
    assert all(policy.action_for(t) is Action.PSEUDONYMIZE for t in PiiType)
    bad = tmp_path / "p.yaml"
    bad.write_text("entities:\n  SSN: block\n")
    with pytest.raises(ValueError, match="unknown PII type"):
        load_policy(bad)
