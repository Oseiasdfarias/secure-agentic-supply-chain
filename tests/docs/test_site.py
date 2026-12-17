"""The study site (Phase 12): every page exists in English and Portuguese, and every number on the numbers
page is the number in the eval report it cites, so a re-run suite cannot leave the site quoting old results."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "site/docs"
REPORTS = ROOT / "evals/reports"
ENGLISH = sorted(p for p in DOCS.rglob("*.md") if not p.name.endswith(".pt-BR.md"))
ROW = re.compile(r"^\|[^|]+\|[^|]+\| `([^`]+)` \| ([^|]+) \| \[([\w.@-]+\.json)\]")


@pytest.mark.parametrize("page", ENGLISH, ids=lambda p: str(p.relative_to(DOCS)))
def test_every_page_has_a_portuguese_twin(page):
    assert page.with_name(page.stem + ".pt-BR.md").exists()


@pytest.mark.parametrize("page", ENGLISH, ids=lambda p: str(p.relative_to(DOCS)))
def test_twins_have_the_same_sections(page):
    twin = page.with_name(page.stem + ".pt-BR.md")
    if not twin.exists():
        pytest.skip("no twin (the test above fails)")

    def headings(p):
        return [line.split(" ", 1)[0] for line in p.read_text().splitlines() if line.startswith("#")]

    assert headings(page) == headings(twin)


def _rows(page: Path) -> list[tuple[str, str, str]]:
    return [m.groups() for line in page.read_text().splitlines() if (m := ROW.match(line))]


@pytest.mark.parametrize("name", ["numbers.md", "numbers.pt-BR.md"])
def test_quoted_numbers_are_the_reports_numbers(name):
    rows = _rows(DOCS / "interview" / name)
    assert len(rows) >= 50
    for metric, value, report in rows:
        actual = json.loads((REPORTS / report).read_text())["metrics"][metric]
        assert float(value) == pytest.approx(actual, abs=0.0005), f"{report} {metric}"


def test_both_languages_quote_the_same_numbers():
    assert _rows(DOCS / "interview/numbers.md") == _rows(DOCS / "interview/numbers.pt-BR.md")
