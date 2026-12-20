"""The P15/P16 measurement runs end to end with small numbers and reports the three findings."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("measure", ROOT / "scripts/measure_claims_and_approvals.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up there
    spec.loader.exec_module(module)
    return module


def test_the_three_measurements_with_small_numbers():
    m = load()
    report = m.report(rounds=5, threads=4, crashes=5, stale=5)
    rows = {r.what: r for r in report}
    claims = rows["two owners in one round"]
    assert claims.before >= 0
    assert claims.after == {"in-memory": 0, "dynamodb": 0, "fake-valkey": 0}
    crash = rows["approved but not executed after a crash"]
    assert crash.before == 5  # the two-step flow, crashing between the steps, every time
    assert crash.after == {"in-memory": 0, "dynamodb": 0, "fake-valkey": 0}
    stale = rows["late writes accepted from a lapsed owner"]
    assert stale.before == 5  # without a fence, every late write lands
    assert stale.after == {"in-memory": 0, "dynamodb": 0, "fake-valkey": 0}
    table = m.markdown(report, "--rounds 5")
    assert "| two owners in one round |" in table
    assert "--rounds 5" in table
