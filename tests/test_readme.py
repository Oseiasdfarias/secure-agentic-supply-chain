import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"


DIAGRAMS = sorted(p.stem for p in (ROOT / "site" / "diagrams").glob("*.html") if "." not in p.stem)


def test_readme_shows_every_diagram_in_light_and_dark():
    text = README.read_text()
    for name in DIAGRAMS:
        assert f'srcset="docs/img/{name}-dark.png"' in text, name
        assert f'src="docs/img/{name}.png"' in text, name
        assert (ROOT / "docs" / "img" / f"{name}.png").is_file(), name
        assert (ROOT / "docs" / "img" / f"{name}-dark.png").is_file(), name


def test_readme_images_resolve():
    for path in re.findall(r'(?:src|srcset)="(docs/[^"]+)"', README.read_text()):
        assert (ROOT / path).is_file(), path


def test_readme_sections_in_order():
    heads = re.findall(r"^## (.+)$", README.read_text(), re.M)
    assert heads == [
        "Why",
        "How it works",
        "Architecture",
        "Agents, RAG and memory",
        "Security by design",
        "Tech stack",
        "Roadmap",
        "Getting started",
        "Diagrams",
        "Design decisions",
        "Disclaimer",
        "License",
    ]


def test_readme_relative_links_resolve():
    links = re.findall(r"\]\((?!https?://|#)([^)\s]+)\)", README.read_text())
    missing = [link for link in links if not (ROOT / link.split("#")[0]).exists()]
    assert missing == []


def test_readme_status_is_complete_and_links_the_docs_site():
    status = next(line for line in README.read_text().splitlines() if line.startswith("> **Status:**"))
    assert "complete" in status
    assert "https://oseiasdfarias.github.io/secure-agentic-supply-chain/" in status


def test_readme_lgpd_claim_is_qualified():
    text = README.read_text()
    assert "anonymized for good" not in text
    assert "Art. 12" in text
