"""P11: the cost report sums tokens and cost per persona and per model alias."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "cost_report", Path(__file__).resolve().parents[1] / "scripts" / "cost_report.py"
)
cost_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cost_report)


def test_sums_per_persona_and_marks_fallbacks():
    lines = [
        {
            "user": "analyst-client",
            "alias": "local-small",
            "provider_model": "ollama_chat/qwen2.5:3b",
            "prompt_tokens": 100,
            "completion_tokens": 10,
            "cost": 0.000002,
            "seconds": 4.0,
        },
        {
            "user": "analyst-client",
            "alias": "local-large",
            "provider_model": "ollama_chat/aya-expanse:8b",
            "prompt_tokens": 50,
            "completion_tokens": 5,
            "cost": 0.000003,
            "seconds": 8.0,
        },
        {
            "user": "supervisor-client",
            "alias": "external",
            "provider_model": "openai/gpt-4o-mini",
            "prompt_tokens": 20,
            "completion_tokens": 2,
            "cost": 0.0001,
            "seconds": 1.0,
        },
    ]
    text = cost_report.report(lines)
    assert "| analyst-client | 2 | 150 | 15 | 0.000005 | 6.0 |" in text
    assert "| supervisor-client | 1 | 20 | 2 | 0.000100 | 1.0 |" in text
    assert "| local-large (ollama_chat/aya-expanse:8b) | 1 |" in text
