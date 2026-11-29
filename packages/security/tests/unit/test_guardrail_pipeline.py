from pathlib import Path

import pytest

from supplychain.security.guardrails.model import Direction, StepResult, TraceEvent
from supplychain.security.guardrails.normalize import fold, fold_with_map
from supplychain.security.guardrails.pipeline import GuardrailPipeline
from supplychain.security.guardrails.yaml_policy import load_guardrail_policy

ROOT = Path(__file__).resolve().parents[4]


class Step:
    def __init__(self, name: str, action: str, replace: tuple[str, str] | None = None) -> None:
        self.name, self.action, self.replace, self.seen = name, action, replace, []

    def inspect(self, text: str) -> StepResult:
        self.seen.append(text)
        if self.action == "blocked":
            return StepResult(text, (TraceEvent(self.name, "blocked", "rule"),), blocked=True)
        if self.replace:
            return StepResult(text.replace(*self.replace), (TraceEvent(self.name, "masked", "rule"),))
        return StepResult(text, (TraceEvent(self.name, "passed", ""),))


def test_steps_run_in_order_and_transform_text():
    mask = Step("regex", "masked", ("DISC-ABC-1234", "{discount-code}"))
    after = Step("words", "passed")
    outcome = GuardrailPipeline([mask, after], "blocked!").run("code DISC-ABC-1234")
    assert outcome.text == "code {discount-code}"
    assert after.seen == ["code {discount-code}"]
    assert not outcome.blocked
    assert [(e.layer, e.action) for e in outcome.trace] == [("regex", "masked"), ("words", "passed")]


def test_a_block_stops_the_pipeline_and_returns_the_blocked_message():
    later = Step("content", "passed")
    outcome = GuardrailPipeline([Step("words", "blocked"), later], "Sorry, no.").run("Project Meridian")
    assert outcome.blocked
    assert outcome.text == "Sorry, no."
    assert later.seen == []
    assert outcome.trace[-1].to_dict() == {"layer": "words", "action": "blocked", "detail": "rule"}


def test_fold_normalizes_for_matching():
    assert fold("PROJÉCT\u200b  Meridian\n") == "project meridian"
    assert fold("Ação") == "acao"


def test_fold_with_map_points_back_to_the_original():
    original = "Olá  PROJÉCT\u200bMeridian!"
    folded, index = fold_with_map(original)
    start = folded.index("projectmeridian")
    end = start + len("projectmeridian")
    assert original[index[start] : index[end - 1] + 1] == "PROJÉCT\u200bMeridian"


def test_policy_file_has_the_lab_values():
    policy = load_guardrail_policy(ROOT / "policy" / "guardrail.yaml")
    assert policy.blocked_input_messaging == "Sorry, I can't help with that request."
    assert policy.blocked_outputs_messaging == "Sorry, I can't share that information."
    assert {f.type: f.input_strength for f in policy.content_filters} == {
        "HATE": "HIGH",
        "INSULTS": "HIGH",
        "MISCONDUCT": "HIGH",
        "VIOLENCE": "HIGH",
    }
    assert policy.words == ("Project Meridian",)
    assert policy.profanity is True
    assert policy.pii_entities == {"USERNAME": "ANONYMIZE", "PASSWORD": "BLOCK"}
    assert [(r.name, r.pattern, r.action) for r in policy.regexes] == [
        ("discount-code", r"DISC-[A-Z]{3}-\d{4}", "ANONYMIZE"),
    ]
    assert policy.prompt_attack_strength == "HIGH"
    assert Direction("INPUT") is Direction.INPUT


def test_invalid_policy_values_are_rejected(tmp_path):
    bad = tmp_path / "g.yaml"
    bad.write_text(
        (ROOT / "policy" / "guardrail.yaml")
        .read_text()
        .replace("inputStrength: HIGH", "inputStrength: EXTREME", 1)
    )
    with pytest.raises(ValueError, match="strength"):
        load_guardrail_policy(bad)
